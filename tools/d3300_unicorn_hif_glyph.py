#!/usr/bin/env python3
"""Run the stock C1.02 HIF header, character lookup and outline in bounded Unicorn.

The ROM-to-RAM executable copy is modeled, not the camera's normal startup.
No display hardware, file/network I/O inside the guest, or guest memory outside
the exact code, stock data and scratch regions declared below.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
from pathlib import Path

from d3300_info_boot_path import signed
from d3300_info_table_evidence import SHA256, SIZE, assert_equal, h, read, u32
from d3300_thumb_caption_probe import Memory, ProbeFault, WALL_SECONDS, exact_image
from d3300_unicorn_caption_probe import run_cpu

ROM, RAM = 0x915C70C0, 0x1003CD60
VECTORS = 0x100E1D84
FONT, FONT_SIZE, FONT_INDEX = 0x905B8470, 0x29BCD, 9
FONTS, LENGTHS = 0x906436C8, 0x90643718
FONT_OBJECT, FONT_DESC, CONTEXT = 0x20000000, 0x20001000, 0x20002000
WORK, POINTS, FLAGS, CONTOURS, TOKENS = (0x20005000 + 4096*n for n in range(5))
RESULT, STACK, RETURN = 0x2000A000, 0x2000C000, 0x20010000
SP = STACK + 0xE00
LIMIT = 20_000
CODE = (
    (0x915C70C0, 0x915C70F4),      # header scaling helper
    (0x915C720C, 0x915C72DE),      # bounded, preallocated buffers
    (0x915C732E, 0x915C73A6),      # stock in-memory stream methods
    (0x915C7472, 0x915C74AA),      # stock in-memory stream initializer
    (0x915C759E, 0x915C7774),      # HIF header after allocator/stream setup
    (0x915C77BA, 0x915C78C0),      # glyph offset/length
    (0x915C7BB2, 0x915C7FF8),      # Unicode index and simple glyph decode
    (0x915C8000, 0x915C85EC),      # resumes after the stock TBB jump table
)
RUNTIME_CODE = tuple((RAM+a-ROM, RAM+b-ROM) for a, b in CODE)


def rt(address: int) -> int:
    return RAM + address - ROM


def rom(address: int) -> int:
    return ROM + address - RAM


def u16(data: bytes, offset: int) -> int:
    return struct.unpack_from("<H", data, offset)[0]


def check_layout(data: bytes) -> bytes:
    exact_image(data)
    pointers = struct.unpack("<20I", read(data, FONTS, 80))
    lengths = struct.unpack("<20I", read(data, LENGTHS, 80))
    for n, (pointer, length) in enumerate(zip(pointers, lengths)):
        assert_equal(read(data, pointer, 4), b"hif\x01", "stock font signature")
        if n < len(pointers)-1:
            assert_equal(pointer + length, pointers[n+1], "font span ends at next resource")
    assert_equal((pointers[FONT_INDEX], lengths[FONT_INDEX]), (FONT, FONT_SIZE), "lookup font extent")
    vectors = struct.unpack("<17I", read(data, rom(VECTORS), 68))
    for n, expected in ((1, 0x915C72DE), (3, 0x915C74E2), (10, 0x915C7CF6),
                        (11, 0x915C8A16), (13, 0x915C7BB2)):
        assert_equal(vectors[n], rt(expected) | 1, "stock RAM font dispatch entry")
    assert_equal((u32(data, 0x9163BB5C), u32(data, 0x9163BB58)), (FONTS, LENGTHS),
                 "independent renderer references the same stock tables")
    for pc in (0x9163B760, 0x9163C1DC):
        branch = u32(data, pc)
        assert_equal(branch & 0xFE000000, 0xFA000000, "A32 renderer calls the Thumb font loader")
        displacement = signed(((branch & 0xFFFFFF) << 2) | ((branch >> 23) & 2), 26)
        assert_equal(pc + 8 + displacement, 0x915CD29C, "shared registration target")
    return read(data, FONT, FONT_SIZE)


class Fixture:
    """Shared guarded initialization and state; each call gets fresh registers."""
    def __init__(self, data: bytes, font: bytes):
        self.mem = Memory()
        for a, b in CODE:
            self.mem.map(rt(a), read(data, a, b-a), "x")
        self.mem.map(rt(0x915C753C), read(data, 0x915C753C, 40), "r")
        self.mem.map(rt(0x915C7FF8), read(data, 0x915C7FF8, 8), "r")
        self.mem.map(VECTORS, read(data, rom(VECTORS), 68), "r")
        for addr, blob, mode in (
            (FONT, font, "r"), (FONT_OBJECT, bytes(184), "rw"), (FONT_DESC, bytes(52), "rw"),
            (CONTEXT, bytes(8772), "rw"), (WORK, bytes(40), "rw"), (RESULT, bytes(16), "rw"),
            (POINTS, bytes(64*8), "rw"), (FLAGS, bytes(64), "rw"), (CONTOURS, bytes(64), "rw"),
            (TOKENS, bytes(128), "rw"), (STACK, bytes(4096), "rw"),
        ):
            self.mem.map(addr, blob, mode)
        self.put(FONT_DESC+4, CONTEXT)
        for off, val in ((4, POINTS), (8, FLAGS), (12, CONTOURS), (16, 64),
                         (20, 32), (28, TOKENS), (32, 128)):
            self.put(WORK+off, val)

    def put(self, address: int, value: int, size: int = 4) -> None:
        self.mem.write(address, size, value, 0)

    def call(self, entry: int, args: tuple[int, ...] = (), *,
             preserved: dict[int, int] | None = None, limit: int = LIMIT):
        assert len(args) <= 5
        regs = [0] * 15
        regs[:min(4, len(args))] = args[:4]
        regs[13], regs[14] = SP, RETURN | 1
        if len(args) == 5:
            self.put(SP, args[4])
        if preserved:
            for n, value in preserved.items():
                regs[n] = value
        cpu, arm, trace = run_cpu(self.mem, regs, rt(entry), RETURN, RUNTIME_CODE, limit=limit)
        # A normal call or an explicitly modeled prologue frame, not a hook that
        # intercepts the firmware operation being measured.
        target_sp = SP + 24 if preserved else SP
        assert_equal(cpu.reg_read(arm.UC_ARM_REG_SP), target_sp, "stock returned with balanced stack")
        if not preserved:
            for n in range(4, 12):
                assert_equal(cpu.reg_read(getattr(arm, f"UC_ARM_REG_R{n}")), regs[n], "callee-saved r%d" % n)
        # Recover modified scratch only. Stock code and inputs are never copied back or altered.
        for region in self.mem.regions:
            if "w" in region.mode:
                region.data[:] = cpu.mem_read(region.base, len(region.data))
        return cpu.reg_read(arm.UC_ARM_REG_R0), trace

    def get(self, address: int, size: int) -> bytes:
        region, offset = self.mem.access(address, size, "r", 0)
        return bytes(region.data[offset:offset+size])

    def load_font(self) -> tuple[int, int]:
        _, setup = self.call(0x915C7472, (FONT_OBJECT, FONT, FONT_SIZE))
        # Interior of loader after its allocator, with the exact six-word push
        # from 0x915C74E2 modeled. All stream callbacks come from original ROM.
        self.put(SP+20, RETURN | 1)
        result, header = self.call(
            0x915C759E, preserved={4: FONT_OBJECT, 5: CONTEXT, 6: FONT_DESC, 7: 0},
        )
        assert_equal(result, 0, "HIF parser success")
        assert_equal(self.mem.read(FONT_DESC+36, 4, 0), FONT_OBJECT, "HIF parser binds font")
        return len(setup), len(header)

    def glyph(self, char: str, *, result_ptr: int = RESULT) -> dict:
        rc, lookup = self.call(0x915C7CF6, (FONT_DESC, ord(char), RESULT+8))
        assert_equal(rc, 0, "HIF Unicode lookup result")
        offset = self.mem.read(RESULT+8, 4, 0)
        self.put(WORK, 0)
        rc, decode = self.call(0x915C7D12, (FONT_DESC, WORK, offset, 0, result_ptr))
        assert_equal(rc, 0, "stock simple glyph decode")
        points_at, npoints = struct.unpack("<IH", self.get(RESULT, 6))
        ncontours = self.mem.read(WORK, 2, 0)
        assert_equal(points_at, POINTS, "stock returns to guarded outline buffer")
        assert 0 < npoints <= 64 and 0 < ncontours <= 32
        return {
            "char": char, "glyph_offset": h(offset),
            "points": list(struct.iter_unpack("<ii", self.get(POINTS, npoints*8))),
            "flags": list(self.get(FLAGS, npoints)),
            "contour_ends": list(struct.unpack("<"+"H"*ncontours, self.get(CONTOURS, ncontours*2))),
            "lookup_instructions": len(lookup), "decode_instructions": len(decode),
        }


def reference(font: bytes, char: str) -> dict:
    """Independent data-layout decoder for the stored uncomposited test outlines."""
    mapping, segments, body = struct.unpack_from("<3I", font, 40)
    code = ord(char)
    gid = next(base+code-start for start, base, span in (
        struct.unpack_from("<3H", font, mapping+2+6*i) for i in range(u16(font, mapping))
    ) if start <= code < start+span)
    cursor = segments+2
    for _ in range(u16(font, segments)):
        first, relative, n = struct.unpack_from("<HIH", font, cursor)
        if first <= gid < first+n:
            offset = body + relative + u16(font, cursor+8+2*(gid-first))
            break
        cursor += 8+2*n
    else:
        raise ProbeFault(f"character {char} is outside the stock segmented font")
    assert_equal(u16(font, offset), 0x192, "reference only covers simple glyph flag shape")
    ncontours, npoints = u16(font, offset+2), u16(font, offset+18)
    assert 0 < ncontours <= 32 and 0 < npoints <= 64
    cursor = offset+20
    contour_ends = list(font[cursor:cursor+ncontours-1]) + [npoints-1]
    cursor += ncontours-1
    nflagbytes = (npoints+7)//8
    flag_bits = int.from_bytes(font[cursor:cursor+nflagbytes], "little")
    flags = [(flag_bits >> i)&1 for i in range(npoints)]
    cursor += nflagbytes
    # Decode the signed coordinate stream explicitly. Top bits choose one-byte
    # deltas for X/Y; lower six bits admit repetitions of the same encoding.
    n = u16(font, cursor)
    tokens = font[cursor+2:cursor+2+n]
    cursor += 2+n
    points = []
    x = y = 0
    for token in tokens:
        lengths = (1 if token & 128 else 2, 1 if token & 64 else 2)
        for _ in range((token & 63)+1):
            dx = int.from_bytes(font[cursor:cursor+lengths[0]], "little", signed=True)
            cursor += lengths[0]
            dy = int.from_bytes(font[cursor:cursor+lengths[1]], "little", signed=True)
            cursor += lengths[1]
            x, y = x+dx, y+dy
            points.append((x, y))
    assert_equal(len(points), npoints, "reference exact outline length")
    return {"glyph_id": gid, "glyph_offset": h(offset), "points": points,
            "flags": flags, "contour_ends": contour_ends}


def verify(data: bytes) -> dict:
    font = check_layout(data)
    f = Fixture(data, font)
    setup, header = f.load_font()
    assert_equal(struct.unpack("<3I", f.get(FONT_OBJECT+124, 12)), struct.unpack_from("<3I", font, 40),
                 "loader gets exact character/segment/outline table offsets")
    results = []
    for char in ("I", "L", "Ж", "О"):
        expected = reference(font, char)
        got = f.glyph(char)
        for key in ("glyph_offset", "points", "flags", "contour_ends"):
            assert_equal(got[key], expected[key], f"{char} stock outline {key}")
        points, flags = got.pop("points"), got.pop("flags")
        xs, ys = zip(*points)
        digest = hashlib.sha256(b"".join(struct.pack("<ii", *entry) for entry in points)).hexdigest()
        results.append({
            "glyph_id": expected["glyph_id"], **got, "points": len(points),
            "bounding_box": [min(xs), min(ys), max(xs), max(ys)],
            "on_curve_points": sum(flags), "outline_sha256_le_i32_xy": digest,
        })
    negatives = {}
    for name, func, evidence in (
        ("unknown_output_address", lambda: f.glyph("I", result_ptr=0xF1000000), "0xF1000000"),
        ("instruction_cap", lambda: f.call(0x915C7CF6, (FONT_DESC, 73, RESULT+8), limit=1), "cap reached"),
        ("within_page_outside_font", lambda: Fixture(data, font[:41]).load_font(), "0x905B8499"),
    ):
        try:
            func()
        except ProbeFault as exc:
            if evidence not in str(exc):
                raise
            negatives[name] = str(exc)
        else:
            raise ProbeFault(f"{name} did not reject the fixture")
    return {
        "input_sha256": SHA256, "font": h(FONT), "font_bytes": FONT_SIZE,
        "relocation": {"rom": h(ROM), "runtime": h(RAM), "font_dispatch": h(VECTORS)},
        "stock_loader_call_sites_rom": [h(0x9163B760), h(0x9163C1DC)],
        "stock_loader_registration_rom": h(0x915CD29C),
        "stock_glyph_coordinates_store_rom": h(0x915C81AE),
        "accepted_code_windows": [
            {"rom_start": h(a), "rom_end_exclusive": h(b), "runtime_start": h(rt(a))}
            for a, b in CODE
        ],
        "caps": {"instructions": LIMIT, "seconds": WALL_SECONDS}, "setup_instructions": setup,
        "header_instructions": header, "glyphs": results, "negative_controls": negatives,
        "contract": "Original CPU code writes outline points/contours into exact guarded host RAM. No raster or LCD claim.",
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("firmware", type=Path)
    ns = p.parse_args()
    with ns.firmware.open("rb") as f:
        try:
            print(json.dumps(verify(f.read(SIZE+1)), indent=2, ensure_ascii=False))
        except (ProbeFault, ValueError) as exc:
            p.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
