#!/usr/bin/env python3
"""Read only: decode D3300 C 1.02 Kr 0x11 switch-field anchors."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import struct
import sys

from d3300_menu_factory import bl
from d3300_menu_routes import at, branch_target


A_BASE = 0xBFC00000
MANIFEST = Path(__file__).resolve().parents[1] / "reports" / "verified-container-manifest.json"
B_SITES = (
    (0, 7, 0x9019AA22, 0x9019AA3C, 0x9019AA42),
    (0, 6, 0x9019AA4E, 0x9019AA68, 0x9019AA6E),
    (0, 5, 0x9019AA7A, 0x9019AA94, 0x9019AA9A),
    (0, 4, 0x9019AAA6, 0x9019AAC0, 0x9019AAC6),
    (0, 3, 0x9019AAD2, 0x9019AAEE, 0x9019AAF4),
    (0, 2, 0x9019AB00, 0x9019AB1A, 0x9019AB20),
    (0, 1, 0x9019AB2C, 0x9019AB46, 0x9019AB4C),
    (0, 0, 0x9019AB58, 0x9019AB72, 0x9019AD66),
    (1, 6, 0x9019AB80, 0x9019AB9A, 0x9019ABA0),
    (1, 4, 0x9019ABAC, 0x9019ABC6, 0x9019ABCC),
    (1, 2, 0x9019ABD8, 0x9019AC04, 0x9019AD66),
    (2, 6, 0x9019AC12, 0x9019AC2C, 0x9019AD66),
    (9, 3, 0x9019AF20, 0x9019AF3A, 0x9019AD66),
)


def verified(path, name):
    item = next(i for i in json.loads(MANIFEST.read_text())["entries"] if i["name"] == name)
    image = path.read_bytes()
    if len(image) != item["length"] or hashlib.sha256(image).hexdigest() != item["sha256"]:
        raise ValueError(f"{path.name}: expected decoded stock {name}")
    return image


def a_at(data, address, count):
    offset = address - A_BASE
    if offset < 0 or offset + count > len(data):
        raise ValueError(f"Outside the A image: {address:#x}")
    return data[offset:offset+count]


def tx_pair(raw, bases):
    move_in, extract, move_out, insert = struct.unpack(">4H", raw)
    if move_in not in bases or move_out != 0x65D8 or extract >> 8 != 0xFD or insert >> 8 != 0xFB:
        raise ValueError("Not a supported TX16 BEXT/BINS pair")
    return bases[move_in] + (extract & 31), (extract >> 5) & 7, insert & 31, (insert >> 5) & 7


def b_fields(data):
    for byte, bit, extract, arg, call in B_SITES:
        for addr in (extract, extract+4):
            first, second = struct.unpack("<2H", at(data, addr, 4))
            lsb = ((second >> 12) & 7) * 4 + ((second >> 6) & 3)
            if first & 0xFFF0 != 0xF3C0 or second & 31 or lsb != (byte % 4) * 8 + bit:
                raise ValueError(f"Unexpected Thumb UBFX at {addr:#x}")
        movs, = struct.unpack("<H", at(data, arg, 2))
        if movs >> 8 != 0x21 or bl(data, call) != 0x9019A98A:
            raise ValueError(f"Unexpected event construction at {arg:#x}")
        if (byte, bit) == (0, 0):
            branch, = struct.unpack("<H", at(data, 0x9019AB76, 2))
            if branch != 0xE0F5 or at(data, 0x9019AD64, 2) != bytes.fromhex("2046"):
                raise ValueError("Unexpected shared event call path for byte 0 bit 0")
        if (byte, bit) in ((1, 2), (2, 6)):
            tail = arg + 4
            bridge = branch_target(tail, struct.unpack("<H", at(data, tail, 2))[0])
            if (bridge != call - 2
                    or at(data, extract - 8, 8) != bytes.fromhex("daf80010 d8f80020")
                    or at(data, arg + 2, 2) != bytes.fromhex("6a46")):
                raise ValueError(f"Unexpected shared event path at {arg:#x}")
        if (byte, bit) == (9, 3):
            base = 0x9019AA08
            trampoline = base + 2 * at(data, base + byte, 1)[0]
            target = branch_target(trampoline, struct.unpack("<H", at(data, trampoline, 2))[0])
            tail = branch_target(0x9019AF3E, struct.unpack("<H", at(data, 0x9019AF3E, 2))[0])
            if (target != extract - 8 or tail != call - 2
                    or at(data, target, 8) != bytes.fromhex("daf80810 d8f80820")):
                raise ValueError("Unexpected branch path for byte 9 bit 3")
        yield (byte, bit), (movs & 255, call)


def rows(a, b):
    if a_at(a, 0xBFC3A19C, 16) != bytes.fromhex("f7d7 49ea f627 4900 9960 653b 9901 9982"):
        raise ValueError("Unexpected A literal-table block")
    alt, out, src = struct.unpack(">3I", a_at(a, 0xBFCA3E20, 12))
    size, _, _, _, tx, _ = struct.unpack(">4BII", a_at(a, 0xBFCAB69C + 12 * 0x11, 12))
    if out != 0xFFFF4D10 or tx != out or size != 18:
        raise ValueError("Unexpected A transmit descriptor for Kr 0x11")
    events = dict(b_fields(b))
    seen = set()
    if a_at(a, 0xBFC3A206, 6) != bytes.fromhex("6759 4a04 65ea"):
        raise ValueError("Unexpected base address for A byte 9 source")
    primary = range(0xBFC3A1AC, 0xBFC3A204, 8)
    pairs = [(pc, tx_pair(a_at(a, pc, 8), {0x65DC: src, 0x65DB: alt})) for pc in primary]
    for pc, register in ((0xBFC3A236, 0x65DA), (0xBFC3A3DA, 0x65DB)):
        pairs.append((pc, tx_pair(a_at(a, pc, 8), {register: alt + 4})))
    for pc, (address, src_bit, byte, bit) in pairs:
        if (byte, bit) in seen or byte >= size:
            raise ValueError(f"Unexpected bit destination at {pc:#x}")
        seen.add((byte, bit))
        event, call = events.get((byte, bit), (None, None))
        yield byte, bit, address, src_bit, pc, event, call


def hex_or_empty(value):
    return "" if value is None else f"0x{value:X}"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("a", type=Path, help="decoded a860_010101.bin")
    parser.add_argument("b", type=Path, help="decoded b860_102.bin")
    args = parser.parse_args()
    try:
        table = list(rows(verified(args.a, "a860_010101.bin"), verified(args.b, "b860_102.bin")))
    except (OSError, ValueError, struct.error) as error:
        parser.error(str(error))
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(("packet_byte", "packet_bit", "a_ram", "a_bit", "a_pair_pc", "b_event", "b_call_pc"))
    for byte, bit, address, src_bit, pc, event, call in table:
        writer.writerow((byte, bit, hex_or_empty(address), src_bit, hex_or_empty(pc),
                         hex_or_empty(event), hex_or_empty(call)))


if __name__ == "__main__":
    main()
