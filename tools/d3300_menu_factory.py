#!/usr/bin/env python3
"""Read-only CMENUViewCreator selector index for the exact C 1.02 B image."""
from __future__ import annotations

import argparse
from collections import defaultdict
import csv
import hashlib
import io
from pathlib import Path
import re
import struct
import sys

from d3300_menu_routes import BASE, EXPECTED_SHA256, at, branch_target, check

REPORT = Path(__file__).resolve().parents[1] / "reports/menu-views.csv"
FIELDS = ("selectors", "manager_28", "case_pc", "factory", "constructor",
          "vptr_store", "vtable", "class", "selector_field")
LIMIT = 0x1BA


def half(data, pc):
    return struct.unpack("<H", at(data, pc, 2))[0]


def word(data, pc):
    return struct.unpack("<I", at(data, pc, 4))[0]


def bl(data, pc):
    a, b = struct.unpack("<HH", at(data, pc, 4))
    if a & 0xF800 != 0xF000 or b & 0xD000 != 0xD000:
        raise ValueError(f"Expected Thumb BL at {pc:#x}")
    sign = (a >> 10) & 1
    i1 = 1 ^ sign ^ ((b >> 13) & 1)
    i2 = 1 ^ sign ^ ((b >> 11) & 1)
    return (pc + 4 - (sign << 24) + (i1 << 23) + (i2 << 22)
            + ((a & 0x3FF) << 12) + ((b & 0x7FF) << 1))


def instructions(data, start, size):
    """Walk instruction boundaries in the straight-line constructor prefix."""
    pc = start
    while pc < start + size:
        h = half(data, pc)
        yield pc, h
        if h & 0xFF00 == 0xBD00:
            break
        pc += 4 if h >= 0xE800 else 2


def vptr(data, ctor):
    # Match a PC-relative literal with a CMENU RTTI name, then the store of
    # that register at the object origin. A plain name reference is insufficient.
    aliases = {0}
    candidates = {}
    for pc, op in instructions(data, ctor, 84):
        if op == 0x4604:  # mov r4,r0
            aliases.add(4)
        if op & 0xF800 == 0x4800:
            reg = (op >> 8) & 7
            table = word(data, ((pc + 4) & ~3) + 4 * (op & 255))
            candidates.pop(reg, None)
            if 0x91500000 <= table < 0x91560000 and word(data, table - 8) == 0:
                info = word(data, table - 4)
                name_at = word(data, info + 4)
                name = at(data, name_at, 96).split(b"\0", 1)[0]
                match = re.fullmatch(rb"(\d+)(CMENU\w+)", name)
                if match and int(match[1]) == len(match[2]):
                    candidates[reg] = (table, match[2].decode("ascii"))
        for reg, (table, name) in candidates.items():
            stored = any(op == (0x6000 | (rn << 3) | reg) for rn in aliases)
            if op == 0xF840:  # str Rt,[r0],#imm or [r0,#-imm] after advancing r0
                arg = half(data, pc + 2)
                if arg >> 12 == reg:
                    stored = (arg & 0xF00) == 0xB00
                    if arg & 0xF00 == 0xC00:
                        check(data, ctor + 8, struct.pack("<HH", 0xF100, arg & 255))
                        stored = True
            if stored:
                return pc, table, name
    raise ValueError(f"Unresolved constructor at {ctor:#x}")


def case_details(data, pc):
    check(data, pc, bytes.fromhex("a068 6946"))  # r0 = creator[8], r1 = sp
    ret = pc + 8
    if half(data, ret) != 0xBD38:
        ret = branch_target(ret, half(data, ret))
    check(data, ret, bytes.fromhex("38bd"))
    factory = bl(data, pc + 4)
    check(data, factory, bytes.fromhex("70b5 0646 0d46 0521"))
    size_op = half(data, factory + 8)
    if size_op >> 8 == 0x20:
        call = factory + 10
    elif size_op in (0xF44F, 0xF240, 0xF640):
        call = factory + 12
    else:
        raise ValueError(f"Unknown size instruction at {factory + 8:#x}")
    if bl(data, call) != 0x900F01A8:
        raise ValueError("Unexpected allocation call")
    check(data, call + 4, bytes.fromhex("0400"))
    check(data, call + 8, bytes.fromhex("2068 0168 2046 8847 0028"))
    check(data, call + 20, bytes.fromhex("2246 3146"))
    ctor = bl(data, call + 24)
    store, table, name = vptr(data, ctor)
    tail = call + 28
    if factory == 0x901EA7EC:
        check(data, tail, bytes.fromhex("0028 0cd0 00f1a800"))
        check(data, 0x901EA82C, bytes.fromhex("2968 40f8a819 70bd"))
        field = "0xA8"
    else:
        if half(data, tail) == 0x2800:
            check(data, tail + 2, bytes.fromhex("02d0"))
            tail += 4
        check(data, tail, bytes.fromhex("2968 c0f89810"))
        ret = tail + 6
        if half(data, ret) != 0xBD70:
            ret = branch_target(ret, half(data, ret))
        check(data, ret, bytes.fromhex("70bd"))
        field = "0x98"
    return (factory, ctor, store, table, name, field)


def routes(data):
    if hashlib.sha256(data).hexdigest() != EXPECTED_SHA256:
        raise ValueError("Unexpected SHA-256, expected decoded D3300 C 1.02 B")
    check(data, 0x90033434, bytes.fromhex("0b49 8460 0160"))
    check(data, 0x90033464, struct.pack("<I", 0x9151DB70))
    check(data, 0x9151DB7C, struct.pack("<II", 0x900E5371, 0x9003344F))
    check(data, 0x900E5370, bytes.fromhex("70b5 0546 0068 0269 2846 9047"))
    check(data, 0x9003344E, bytes.fromhex("38b5 ed29 0446 4ff00000 0091 05d0 05dc ec29 04d2 04e0"))
    # Each ADD pc,r2 uses a byte displacement stored as a 32-bit word.
    check(data, 0x90033468, bytes.fromhex("f2e3 dde1 e0e1 8a00 7a44 5268 9744"))
    check(data, 0x90033828, bytes.fromhex("ee39 cc29 00d2 00e0 a0e1 8a00 7a44 5268 9744"))
    def jump(pc):
        return branch_target(pc, half(data, pc))

    mapping = {0xEC: jump(jump(0x9003346C)), 0xED: jump(jump(0x90033468))}
    for table, start, count in [(0x90033478, 0, 236), (0x9003383C, 0xEE, 204)]:
        for index in range(count):
            mapping[start + index] = table + word(data, table + 4 * index)
    check(data, 0x90033B74, bytes.fromhex("38bd"))
    check(data, 0x90033B8A, bytes.fromhex("37f24cfb 0168 d1f89410 8847 b0f5af7f 73d0"))
    check(data, 0x91516F04 + 0x94, struct.pack("<I", 0x9012C285))
    check(data, 0x9012C284, bytes.fromhex("806a 7047"))
    groups = defaultdict(list)
    for selector in range(LIMIT):
        target = mapping[selector]
        if target == 0x90033B8A:
            groups[0x90033B9C, "ne 0x15E"].append(selector)
            groups[jump(0x90033C84), "eq 0x15E"].append(selector)
        else:
            groups[target, ""].append(selector)
    for (pc, condition), ids in groups.items():
        details = (None, None, None, None, "return_zero", "") if pc == 0x90033B74 else case_details(data, pc)
        yield ids, condition, pc, *details


def ranges(values):
    parts = []
    first = last = values[0]
    for value in values[1:]:
        if value != last + 1:
            parts.append((first, last))
            first = value
        last = value
    parts.append((first, last))
    return " ".join(f"{a:#05x}" if a == b else f"{a:#05x}-{b:#05x}" for a, b in parts)


def render(rows):
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(FIELDS)
    for ids, cond, *items in rows:
        writer.writerow([ranges(ids), cond, *(f"0x{x:08X}" if isinstance(x, int) else x for x in items)])
    return out.getvalue()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    choice = parser.add_mutually_exclusive_group()
    choice.add_argument("--id", type=lambda x: int(x, 0), help="View selector, not a button ID")
    choice.add_argument("--find", help="Case-insensitive class substring")
    choice.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    try:
        rows = list(routes(args.image.read_bytes()))
        if args.verify:
            if render(rows) != REPORT.read_text(encoding="utf-8"):
                parser.error("Menu factory catalogue differs from B")
            print(f"Verified {LIMIT} selectors, {len(rows)} grouped paths")
            return
        if args.id is not None:
            rows = [r for r in rows if args.id in r[0]]
        elif args.find:
            rows = [r for r in rows if args.find.lower() in r[-2].lower()]
        if not rows:
            parser.error("No match in the indexed range")
        sys.stdout.write(render(rows))
    except (OSError, ValueError) as err:
        parser.error(str(err))


if __name__ == "__main__":
    main()
