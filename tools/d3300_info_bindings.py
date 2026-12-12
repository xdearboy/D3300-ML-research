#!/usr/bin/env python3
"""Read the C 1.02 B CINFOManager registration stores from the stock image."""
import argparse
import hashlib
from pathlib import Path
import struct

from d3300_menu_routes import EXPECTED_SHA256, at, check


def word(data, pc):
    return struct.unpack("<I", at(data, pc, 4))[0]


def half(data, pc):
    return struct.unpack("<H", at(data, pc, 2))[0]


def rotated_amount(first, second):
    # ThumbExpandImm rotation form, restricted to ADD/SUB.W r0,r0,#imm.
    if first not in (0xF500, 0xF5A0) or second & 0x8F00:
        raise ValueError("Unexpected register or immediate form")
    shift = 16 | ((second >> 11) & 14) | ((second >> 7) & 1)
    return (0x80 | (second & 127)) << (32 - shift)


def stores(data):
    """Track R0 until BX LR. R1 is unchanged by the entire routine."""
    pc = 0x9013B91C
    base = None
    while pc < 0x9013B9A8:
        op = half(data, pc)
        if op >> 8 == 0x48:
            base = word(data, ((pc + 4) & ~3) + 4 * (op & 255))
        elif base is None:
            raise ValueError("Missing base literal")
        elif op >> 8 in (0x30, 0x38):
            base += (op & 255) * (-1 if op & 0x800 else 1)
        elif op in (0xF500, 0xF5A0):
            delta = rotated_amount(op, half(data, pc + 2))
            base += delta if op == 0xF500 else -delta
            pc += 2
        elif op & 0xF83F == 0x6001:  # STR r1,[r0,#imm5*4]
            yield pc, base, ((op >> 6) & 31) * 4
        elif op == 0xF8C0 and half(data, pc + 2) >> 12 == 1:
            yield pc, base, half(data, pc + 2) & 0xFFF
            pc += 2
        else:
            raise ValueError(f"Unknown registration instruction at {pc:#x}")
        pc += 2
    if pc != 0x9013B9A8 or half(data, pc) != 0x4770:
        raise ValueError("Expected BX LR at registration end")


def bindings(data):
    if hashlib.sha256(data).hexdigest() != EXPECTED_SHA256:
        raise ValueError("Expected decoded C 1.02 B SHA-256")
    check(data, 0x900FD4CC, bytes.fromhex("77f1d7fa c4f8440c 20b1 0146 4046 3ef01ffa"))
    check(data, 0x90274A7E, bytes.fromhex("f1f6b7ba"))
    check(data, 0x90165FF0, bytes.fromhex("ed48 7047"))
    receiver = word(data, 0x901663A8)
    return [(pc, base, off, base + off, receiver) for pc, base, off in stores(data)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("--object", type=lambda x: int(x, 0), help="Filter by R0 at the store")
    args = parser.parse_args()
    try:
        rows = bindings(args.image.read_bytes())
    except (OSError, ValueError) as err:
        parser.error(str(err))
    if args.object is not None:
        rows = [r for r in rows if r[1] == args.object]
        if not rows:
            parser.error("No store with that R0 value")
    print("pc,r0,offset,destination,receiver")
    for row in rows:
        print(",".join(f"0x{x:X}" for x in row))


if __name__ == "__main__":
    main()
