#!/usr/bin/env python3
"""Stock D3300 CPU packet capture and a bounded, modeled clear-only device."""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
from dataclasses import dataclass
from pathlib import Path

from d3300_info_table_evidence import SIZE
from d3300_thumb_caption_probe import Memory, ProbeFault, exact_image
from d3300_unicorn_caption_probe import run_cpu
from d3300_unicorn_hif_glyph import rt
from d3300_unicorn_info_gpu_binding import GPU, setup
from d3300_unicorn_info_gpu_command_pool import COMMAND_BASE, SLOT_BYTES
from d3300_unicorn_info_gpu_irq import DEV, initialize, static
from d3300_unicorn_info_gpu_source import registers
from d3300_unicorn_info_gpu_submit import RING, submit
from d3300_unicorn_info_lcd_dispatch import RET
from d3300_unicorn_info_lens_draw import verify as full_draw

PATH = ((0x9161D288, 0x9161D698), (0x9161F36C, 0x9161F424),
        (0x9161F48C, 0x9161F4BC), (0x9161F61C, 0x9161F648),
        (0x9164F41C, 0x9164F42C), (0x916528C8, 0x916528CC),
        (0x9164F4D4, 0x9164F504))
LITERALS = (0x9161F270, 0x9161F648, 0x9161F650, 0x9164F6C4, 0x9161C8B4)
PREFIX = (
    0x46041001, 0, 0x48090001, 0, 0x48392001, 0, 0x48330001, 0, 0x48340001, 0,
    0x48161001, 0, 0x48171001, 0, 0x48300001, 0, 0x48290001, 0, 0x48164001, 2,
    0x48140001, 0, 0x48150001, 0, 0x48260001, 8, 0x48280001, 0, 0x482A0001, 0,
    0x48270001, 0, 0x48390001, 0, 0x480A0001, 0, 0x48391001, 0, 0x48100001, 3,
    0x48318001, 1, 0x480C0001, 0,
)
SUFFIX = (0x4803A001, 0x80000000, 0x48022001, 0)
NWORDS, MAX_DIMENSION, GUARD = 59, 2048, 64
STOCK_TARGET, EXTRA_TARGET = 0x2DD06000, 0x2DD22000


def need(condition: bool, why: str) -> None:
    if not condition:
        raise ProbeFault(why)


def direct_capture(data: bytes, address: int, pitch: int, height: int, fill_flag: int = 0,
                   *, alternate_bank: bool = False) -> tuple[tuple[int, ...], bytes, int]:
    """Call the original driver, not the high-level image allocator."""
    mem, windows = setup(data, PATH, LITERALS)
    aperture, _ = static(data)
    reset, _ = initialize(data, aperture)
    state = bytearray(160)
    struct.pack_into("<I", state, 28, int(alternate_bank))
    struct.pack_into("<4I", state, RING-GPU, COMMAND_BASE, SLOT_BYTES//4, 0, 0)
    mem.map(GPU, state, "rw")
    mem.map(DEV, reset, "r")
    mem.map(COMMAND_BASE, b"\xC4"*SLOT_BYTES, "rw")
    # Intentionally read-only: a native CPU-side image write must fail.
    mem.map(address, b"\xA5"*(pitch*height), "r")
    cpu, _, trace = run_cpu(mem, registers(address, pitch, height, fill_flag, thumb=False),
                           rt(PATH[0][0]), RET, windows, limit=4096, thumb=False)
    ring = bytes(cpu.mem_read(RING, 16))
    base, capacity, count, index = struct.unpack("<4I", ring)
    need((base, capacity, count, index) == (COMMAND_BASE, SLOT_BYTES//4, NWORDS, 0), "unexpected stock queue")
    need(bytes(cpu.mem_read(address, pitch*height)) == b"\xA5"*(pitch*height), "firmware CPU wrote pixels")
    need(bytes(cpu.mem_read(COMMAND_BASE+NWORDS*4, SLOT_BYTES-NWORDS*4)) ==
         b"\xC4"*(SLOT_BYTES-NWORDS*4), "firmware wrote past packet")
    return struct.unpack(f"<{count}I", cpu.mem_read(base, count*4)), ring, len(trace)


@dataclass(frozen=True)
class Clear:
    address: int
    pitch: int
    width: int
    height: int
    pixel: int


def decode(payload: bytes) -> Clear:
    need(len(payload) == NWORDS*4, "unknown clear packet length")
    words = struct.unpack(f"<{NWORDS}I", payload)
    need(words[:44] == PREFIX and words[55:] == SUFFIX, "unknown clear command/state")
    address, encoded_pitch, color, extent = words[45], words[47], words[51], words[53]
    need(words[44:55] == (0x48000001, address, 0x48008001, encoded_pitch,
                         0x48022001, 0, 0x48310004, color, 0, extent, 1),
         "unknown destination/clear group")
    need(not address & 31 and not encoded_pitch & 0xFFFF and color in (0, 0xFFFFFFFF),
         "unknown address alignment, pitch mode or clear value")
    width, height = (extent >> 16)+1, (extent & 0xFFFF)+1
    need(1 <= width <= MAX_DIMENSION and 1 <= height <= MAX_DIMENSION and width == encoded_pitch >> 16,
         "extent outside this full-row clear subset")
    return Clear(address, width*4, width, height, color)


def execute(mem: Memory, slot: int, count_minus_one: int, *, target: int, pitch: int,
            rows: int) -> Clear:
    """Consume captured submit registers in a local model; no IRQ or boot state."""
    need(slot == COMMAND_BASE and count_minus_one == NWORDS-1, "submission outside designated command slot")
    need(1 <= rows <= MAX_DIMENSION and 0 < pitch <= MAX_DIMENSION*4 and not pitch & 31,
         "invalid modeled surface")
    source, start = mem.access(slot, NWORDS*4, "r", 0)
    need("w" not in source.mode, "command snapshot must be immutable")
    cmd = decode(bytes(source.data[start:start+NWORDS*4]))
    need((cmd.address, cmd.pitch) == (target, pitch) and cmd.height <= rows, "target outside declared image")
    image, start = mem.access(target, pitch*rows, "w", 0)
    need(image is not source and image.base == target and start == 0 and len(image.data) == pitch*rows,
         "image region must be the exact disjoint declared surface")
    pixels = struct.pack("<I", cmd.pixel)*(cmd.width*cmd.height)
    image.data[:len(pixels)] = pixels
    return cmd


def guarded_packet(words: tuple[int, ...], *, target: int = STOCK_TARGET,
                   pitch: int = 1920, rows: int = 40) -> Memory:
    mem = Memory()
    mem.map(COMMAND_BASE, struct.pack(f"<{len(words)}I", *words), "r")
    mem.map(target-GUARD, b"\x75"*GUARD, "r")
    mem.map(target, b"\xA5"*(pitch*rows), "rw")
    mem.map(target+pitch*rows, b"\x5A"*GUARD, "r")
    return mem


def observed_changes(base: tuple[int, ...], alt: tuple[int, ...]) -> list[int]:
    return [i for i, (left, right) in enumerate(zip(base, alt, strict=True)) if left != right]


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stock_b", type=Path)
    args = p.parse_args()
    with args.stock_b.open("rb") as stream:
        data = stream.read(SIZE+1)
    exact_image(data)
    full = full_draw(data)["stock_image"]
    base, _, _ = direct_capture(data, STOCK_TARGET, 1920, 40)
    need(base == tuple(int(word, 16) for word in full["queued_words"]),
         "separate driver entry did not reproduce the full original allocator packet")

    cases = (
        ("target", (EXTRA_TARGET, 1920, 40, 0), [45]),
        ("pitch", (STOCK_TARGET, 1888, 40, 0), [47, 53]),
        ("rows", (STOCK_TARGET, 1920, 39, 0), [53]),
        ("flag", (STOCK_TARGET, 1920, 40, 1), [51]),
        ("nonboolean_flag", (STOCK_TARGET, 1920, 40, 0x12345678), [51]),
    )
    controls = []
    for name, values, expected in cases:
        words, _, steps = direct_capture(data, *values)
        need(observed_changes(base, words) == expected, f"stock {name} control changed wrong words")
        clear = decode(struct.pack(f"<{len(words)}I", *words))
        address, pitch, height, color = values
        need((clear.address, clear.pitch, clear.height, clear.pixel) ==
             (address, pitch, height, 0xFFFFFFFF if color else 0), f"stock {name} control mismatch")
        controls.append({"name": name, "changed_indices": expected, "cpu_steps": steps,
                         "old_new_words": [[f"0x{base[i]:08X}", f"0x{words[i]:08X}"] for i in expected]})

    modeled = []
    for name, values in (("actual_image", (STOCK_TARGET, 1920, 40, 0)),
                         ("allones_partial_other_buffer", (EXTRA_TARGET, 1888, 39, 1))):
        address, pitch, height, color = values
        words, ring, _ = direct_capture(data, *values)
        slots = struct.pack("<3I", *(COMMAND_BASE+i*SLOT_BYTES for i in range(3)))
        capture = submit(data, slots, ring, words, aperture=0xA1100000, command_memory=0)
        mem = guarded_packet(words, target=address, pitch=pitch)
        before = tuple(bytes(r.data) for r in mem.regions)
        regs = capture["writes"]
        cmd = execute(mem, int(regs["0x50"], 16), regs["0x54"], target=address, pitch=pitch, rows=40)
        after = tuple(bytes(r.data) for r in mem.regions)
        need(after[:2] == before[:2] and after[3:] == before[3:], "model wrote command or guard bytes")
        expected = bytes([0xFF if color else 0])*(pitch*height)+b"\xA5"*(pitch*(40-height))
        need(after[2] == expected, "modeled target bytes differ from independent byte oracle")
        modeled.append({"name": name, "target": f"0x{address:08X}", "bytes_written": pitch*height,
                        "image_sha256": hashlib.sha256(after[2]).hexdigest(), "clear": cmd.__dict__,
                        "command_and_guards_unchanged": True, "capture": regs})

    alternate, _, _ = direct_capture(data, STOCK_TARGET, 1920, 40, alternate_bank=True)
    narrow_alignment, _, _ = direct_capture(data, STOCK_TARGET, 1936, 40)
    for name, words, slot, count in (
        ("original_alternate_bank", alternate, COMMAND_BASE, 58),
        ("original_alternate_alignment", narrow_alignment, COMMAND_BASE, 58),
        ("known_packet_one_word_corrupted", (0,)+base[1:], COMMAND_BASE, 58),
        ("known_packet_changed_guard_target", base[:45]+(STOCK_TARGET-32,)+base[46:], COMMAND_BASE, 58),
        ("known_packet_excess_height", base[:53]+(base[53]+1,)+base[54:], COMMAND_BASE, 58),
        ("submit_wrong_count", base, COMMAND_BASE, 59),
        ("submit_wrong_slot", base, COMMAND_BASE+SLOT_BYTES, 58),
    ):
        mem = guarded_packet(words)
        before = tuple(bytes(r.data) for r in mem.regions)
        try:
            execute(mem, slot, count, target=STOCK_TARGET, pitch=1920, rows=40)
        except ProbeFault as exc:
            need(tuple(bytes(r.data) for r in mem.regions) == before, "rejected packet mutated memory")
            controls.append({"name": name, "rejected": str(exc), "writes": 0,
                             "changed_indices": observed_changes(base, words)})
        else:
            raise AssertionError(f"invalid packet unexpectedly accepted: {name}")
    print(json.dumps({"source": "stock B driver export; resulting clear writes are modeled",
                      "limits": "one known clear packet, no hardware backing, glyphs, interrupt, or scanout",
                      "native": {"words": NWORDS, "matches_full_stock_draw": True,
                                 "address_word": 45, "pitch_word": 47, "fill_word": 51, "extent_word": 53},
                      "positive": modeled, "controls": controls}, indent=2))


if __name__ == "__main__":
    main()
