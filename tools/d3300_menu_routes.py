#!/usr/bin/env python3
"""Read only. Decode the two C 1.02 top-view action tables and check the report."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import struct

from d3300_lab import BASE
from d3300_tkernel_veneer_audit import EXPECTED_SHA256

VIRTUAL_TABLE = 0x9151D874
REPORT = Path(__file__).resolve().parents[1] / "reports/verified-ui-routing-catalogue.json"
TABLES = {
    "tbb3_view_action_router": (0x44, 0x90254E1C, 0x90254E70, 0x90254E52),
    "tbb4_view_action_router": (0x48, 0x90254F64, 0x90254F96, 0x90254F90),
}


def at(data, pc, count):
    pos = pc - BASE
    if pos < 0 or pos + count > len(data):
        raise ValueError(f"Outside B image at 0x{pc:08X}")
    return data[pos:pos+count]


def check(data, pc, expected):
    if at(data, pc, len(expected)) != expected:
        raise ValueError(f"Unexpected instruction at 0x{pc:08X}")


def method(data, offset):
    tagged, = struct.unpack("<I", at(data, VIRTUAL_TABLE + offset, 4))
    if not tagged & 1:
        raise ValueError(f"Expected Thumb entry at slot +0x{offset:X}")
    pc = tagged - 1
    at(data, pc, 2)
    return pc


def slot_offset(instruction):
    """Thumb-2 LDR.W r2,[r0,#imm12]. Keep Rt out of the byte offset."""
    first, second = struct.unpack("<HH", instruction)
    if first != 0xF8D0 or second >> 12 != 2:
        raise ValueError("Expected ldr.w r2,[r0,#imm12]")
    offset = second & 0xFFF
    if offset % 4:
        raise ValueError("Unaligned vtable offset")
    return offset


def branch_target(pc, halfword):
    if halfword & 0xF800 != 0xE000:
        raise ValueError(f"Expected narrow B at 0x{pc:08X}")
    delta = (halfword & 0x3FF) - (halfword & 0x400)
    return pc + 4 + 2 * delta


def decode_table(data, view_slot, start, bypass, invoke):
    # CMP r5,#29 / BHS bypass / TBB [pc,r5]. BHS is a positive offset here.
    check(data, start - 8, struct.pack("<4H", 0x2D1D, 0xD200 | ((bypass - start + 2) // 2),
                                      0xE8DF, 0xF005))
    check(data, invoke, bytes.fromhex("394620469047" if view_slot == 0x44 else "314620469047"))
    check(data, bypass, bytes.fromhex("0120"))
    rows = []
    for logical_id, entry in enumerate(at(data, start, 29)):
        pc = start + 2 * entry
        slot = target = None
        if pc != bypass:
            check(data, pc, bytes.fromhex("2068"))  # ldr r0,[r4]
            slot = slot_offset(at(data, pc + 2, 4))
            # The second case falls through to the common BLX. Others branch.
            if pc + 6 != invoke:
                jump, = struct.unpack("<H", at(data, pc + 6, 2))
                if branch_target(pc + 6, jump) != invoke:
                    raise ValueError(f"Invalid case join at 0x{pc:08X}")
            target = method(data, slot)
        rows.append({
            "logical_id": logical_id, "logical_id_hex": f"0x{logical_id:02X}",
            "byte_offset": entry, "target_pc": f"0x{pc:08X}",
            "vtable_slot_offset": None if slot is None else f"+0x{slot:X}",
            "top_menu_view_handler": None if target is None else f"0x{target:08X}",
            "immediate_bx_lr": None if target is None else at(data, target, 2) == b"\x70\x47",
        })
    return {
        "branch_instruction": f"0x{start-4:08X}", "table_base": f"0x{start:08X}",
        "range_check_instruction": f"0x{start-8:08X} (cmp r5, #0x1D)",
        "entry_count": len(rows), "default_unhandled_target": f"0x{bypass:08X}",
        "view_slot": f"+0x{view_slot:X}", "router": f"0x{method(data, view_slot):08X}",
        "entries": rows,
    }


def analyze(data):
    if hashlib.sha256(data).hexdigest() != EXPECTED_SHA256:
        raise ValueError("Expected the decoded C 1.02 B SHA-256")
    return {key: decode_table(data, *spec) for key, spec in TABLES.items()}


def verify(data, tables, catalogue):
    if catalogue["metadata"]["sha256"] != EXPECTED_SHA256:
        raise ValueError("Catalogue digest mismatch")
    for key, decoded in tables.items():
        recorded = catalogue[key]
        for field, value in decoded.items():
            if field != "entries" and recorded.get(field) != value:
                raise ValueError(f"{key} mismatch in {field}")
        if len(recorded["entries"]) != len(decoded["entries"]):
            raise ValueError(f"{key} entry count mismatch")
        for expected, row in zip(decoded["entries"], recorded["entries"]):
            for field, value in expected.items():
                if field not in row or row[field] != value:
                    raise ValueError(f"{key} ID {expected['logical_id']} mismatch in {field}")
    for offset, row in catalogue["top_menu_view_control_slots"]["slots"].items():
        if method(data, int(offset, 0)) != int(row["target"], 0):
            raise ValueError(f"Top-menu slot {offset} mismatch")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("firmware", type=Path)
    parser.add_argument("--verify", action="store_true", help="Compare every row with the catalogue")
    parser.add_argument("--json", action="store_true", help="Print both decoded tables")
    args = parser.parse_args()
    try:
        data = args.firmware.read_bytes()
        tables = analyze(data)
        if args.verify:
            verify(data, tables, json.loads(REPORT.read_text(encoding="utf-8")))
    except (OSError, KeyError, ValueError, TypeError) as error:
        parser.exit(1, f"ERROR {error}\n")
    if args.json:
        print(json.dumps(tables, indent=2))
    else:
        for table in tables.values():
            rows = table["entries"]
            methods = sum(row["top_menu_view_handler"] is not None for row in rows)
            returns = sum(row["immediate_bx_lr"] is True for row in rows)
            print(f"{table['view_slot']}  {methods}/{len(rows)} virtual calls, {returns} immediate returns")


if __name__ == "__main__":
    main()
