#!/usr/bin/env python3
"""Call and return from the complete stock C1.02 CGUICText locale API in Unicorn."""
from __future__ import annotations

import argparse
import json
import struct
from pathlib import Path

from d3300_info_boot_path import loc
from d3300_info_table_evidence import SIZE, SHA256, assert_equal, h, read, u32
from d3300_lens_warning_evidence import CODE_UNITS, read_layout
from d3300_thumb_caption_probe import LIMIT, WALL_SECONDS, Memory, ProbeFault, exact_image
from d3300_unicorn_caption_probe import run_cpu

DECODER = (0x90165904, 0x901659AE)
LOOKUP = (0x90165AE8, 0x90165BAC)
WINDOWS = (DECODER, LOOKUP)
COUNT, STACK, STACK_TOP = 0x20001000, 0x20004000, 0x20004FF8
OBJECT, OUTPUT, CACHE, META = 0x20002000, 0x20003000, 0x20005000, 0x20006000
SCRATCH_BYTES, CACHE_BYTES = 4096, 512


def memory_for(data: bytes, cached: tuple[bytes, bytes] | None) -> Memory:
    memory = Memory()
    for lo, hi in WINDOWS:
        memory.map(lo, read(data, lo, hi - lo), "x")
    for lo, span in (
        (0x90165BD0, 48),                # original literal pool shared by both functions
        (CODE_UNITS, 1 << 16),           # original 15-bit symbol table
        (0x91429274, 36 * 4),            # type-0 locale metadata
        (0x91429304, 5 * 4 + 36 * 4),    # group pointer prefix and locale selector array
        (0x90914F9C, 3 * 36 * 4),        # offset, data, and per-resource tuning pointer arrays
        (0x906436C8, 40 * 4),            # pair of twenty-word font metadata tables
        (0x90644E54, 36 + 1454),         # locale byte table and resource-type map
        (0x91427BB4, 1),                # type-0 byte selected by this family
        (0x90645426, 2 * 2 * 1454),      # two arrays of per-caption u16 metrics
    ):
        memory.map(lo, read(data, lo, span), "r")
    for index in (1, 11):
        offsets_at, text_at, offsets = read_layout(data, index)
        memory.map(offsets_at, read(data, offsets_at, 4 * len(offsets)), "r")
        memory.map(text_at, read(data, text_at, offsets[-1]), "r")
        style_at = u32(data, 0x909150BC + 4 * index)
        memory.map(style_at, read(data, style_at, 1454), "r")

    output, entries = cached if cached is not None else (
        bytes(SCRATCH_BYTES), struct.pack("<HH", 0xFFFF, 0) * 128,
    )
    assert_equal((len(output), len(entries)), (SCRATCH_BYTES, CACHE_BYTES), "cache fixture shape")
    stack = bytearray(4096)
    struct.pack_into("<I", stack, STACK_TOP - STACK, META)  # caller's fifth argument
    memory.map(STACK, stack, "rw")
    memory.map(COUNT, bytes(4), "rw")
    memory.map(OBJECT, struct.pack("<III", 0, OUTPUT, CACHE), "r")
    memory.map(OUTPUT, output, "rw")
    memory.map(CACHE, entries, "rw")
    memory.map(META, bytes(20), "rw")
    return memory


def call(data: bytes, selector: int, resource: int, cached: tuple[bytes, bytes] | None = None,
         *, meta_pointer: int = META) -> tuple[dict, tuple[bytes, bytes]]:
    if selector not in (3, 15) or resource not in (149, 150, 151, 217):
        raise ValueError("unverified locale or resource")
    memory = memory_for(data, cached)
    if meta_pointer != META:
        memory.write(STACK_TOP, 4, meta_pointer, LOOKUP[0])
    registers = [0] * 15
    registers[:4] = OBJECT, resource, selector, COUNT
    for reg in range(4, 12):
        registers[reg] = 0x3101C000 + reg
    registers[13], registers[14] = STACK_TOP, LOOKUP[1] | 1
    cpu, arm, trace = run_cpu(memory, registers, LOOKUP[0], LOOKUP[1], WINDOWS)
    assert_equal(cpu.reg_read(arm.UC_ARM_REG_SP), STACK_TOP, "stock function returned with its caller stack")
    assert_equal(
        [cpu.reg_read(getattr(arm, f"UC_ARM_REG_R{n}")) for n in range(4, 12)],
        registers[4:12], "stock function preserved callee-saved registers",
    )
    out = cpu.reg_read(arm.UC_ARM_REG_R0)
    size = struct.unpack("<I", cpu.mem_read(COUNT, 4))[0]
    if not OUTPUT <= out < out + size <= OUTPUT + SCRATCH_BYTES or size & 1:
        raise ProbeFault("return span left the UTF-16 buffer")
    meta = bytes(cpu.mem_read(META, 20))
    font_pointer, font_word, metric_a, metric_b = struct.unpack_from("<IIHH", meta)
    record = {
        "caller_entry": h(LOOKUP[0]), "return_pc": h(cpu.reg_read(arm.UC_ARM_REG_PC)),
        "selector": selector, "resource": resource,
        "text": bytes(cpu.mem_read(out, size)).decode("utf-16le", errors="strict"),
        "output_bytes": size, "output_buffer_offset": out - OUTPUT,
        "instructions": len(trace), "decoder_loop_traversals": trace.count(0x90165964),
        "font_data_pointer": h(font_pointer), "font_metadata_word": h(font_word),
        "per_resource_metrics": [metric_a, metric_b], "font_metadata_bytes": list(meta[12:17]),
        "mapped_regions": len(memory.regions), "declared_bytes": sum(len(part.data) for part in memory.regions),
    }
    saved = bytes(cpu.mem_read(OUTPUT, SCRATCH_BYTES)), bytes(cpu.mem_read(CACHE, CACHE_BYTES))
    return record, saved


def verify(data: bytes) -> dict:
    exact_image(data)
    results, warmth = [], []
    for selector, expected in ((3, "Lens not attached"), (15, "Объектив не присоединен")):
        cold, cache = call(data, selector, 150)
        warm, warm_cache = call(data, selector, 150, cache)
        assert_equal(cold["text"], expected, "complete firmware localization")
        assert_equal(warm["text"], expected, "complete firmware cache hit")
        assert_equal(warm_cache, cache, "cache hit leaves stock output/cache bytes unchanged")
        assert_equal(warm["decoder_loop_traversals"], 0, "cache hit bypasses symbol loop")
        if cold["decoder_loop_traversals"] <= 0 or warm["instructions"] >= cold["instructions"]:
            raise ProbeFault("expected distinct cold and warmed decoder execution")
        results.append(cold)
        warmth.append(warm)

    first, cache = call(data, 3, 149)
    second, cache = call(data, 3, 150, cache)
    assert_equal(second["output_buffer_offset"], first["output_bytes"], "second cache item follows first")
    assert_equal(second["text"], results[0]["text"], "second cache item retains requested text")
    try:
        call(data, 3, 150, meta_pointer=0xF1000000)
    except ProbeFault as exc:
        fault = str(exc)
        if "0xF1000000" not in fault:
            raise
    else:
        raise ProbeFault("unmapped metadata write did not stop")
    return {
        "engine": "Unicorn Cortex-A9 Thumb-2 (not board/CPU identification)",
        "image_sha256": SHA256,
        "windows": [{**loc(lo), "end_exclusive": loc(hi)} for lo, hi in WINDOWS],
        "caps": {"instructions": LIMIT, "seconds": WALL_SECONDS},
        "stock_cold": results, "stock_warm": warmth,
        "second_cached_offset": second["output_buffer_offset"],
        "unmapped_metadata_guard": fault,
        "limits": "Full CGUICText lookup and its decoder, not font rasterization, first frame or natural boot.",
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("firmware", type=Path)
    args = p.parse_args()
    with args.firmware.open("rb") as f:
        try:
            print(json.dumps(verify(f.read(SIZE + 1)), indent=2, ensure_ascii=False))
        except (ValueError, ProbeFault) as exc:
            p.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
