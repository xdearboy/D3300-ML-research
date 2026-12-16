#!/usr/bin/env python3
"""Verify read-only C1.02 INFO table backing candidates; never run firmware."""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
from pathlib import Path

BASE = 0x90020000
SIZE = 23_854_986
SHA256 = "c7eb89f1a8e699fdd92c907989682d6d8746a46648436137cbd7e138f9afc3ff"
RAM = 0x1010778C
COUNT, STRIDE = 84, 40
SPAN = COUNT * STRIDE
RESOURCE_WORD = 12


def h(value: int) -> str:
    return f"0x{value:08X}"


def read(data: bytes, address: int, n: int) -> bytes:
    offset = address - BASE
    if not 0 <= offset <= len(data) - n:
        raise ValueError(f"unbacked ROM address {h(address)} +{n}")
    return data[offset:offset + n]


def u32(data: bytes, address: int) -> int:
    return struct.unpack("<I", read(data, address, 4))[0]


def assert_equal(observed, expected, label: str):
    if observed != expected:
        raise ValueError(f"{label}: expected {expected!r}, got {observed!r}")


def literal(data: bytes, site: int) -> int:
    """Address of a positive PC-relative Thumb/Thumb-2 word literal."""
    first, second = struct.unpack("<HH", read(data, site, 4))
    pc = (site + 4) & ~3
    if first >> 11 == 0b01001:
        return pc + (first & 255) * 4
    if first == 0xF8DF:
        return pc + (second & 4095)
    raise ValueError(f"not a supported literal load at {h(site)}")


def arm_lit(data: bytes, site: int, register: int) -> int:
    op = u32(data, site)
    assert_equal(op >> 12, 0xE59F0 + register, h(site))
    return u32(data, site + 8 + (op & 4095))


def adjust_offset(data: bytes, site: int, expected_pool: int, expected_payload: int) -> int:
    pool = literal(data, site)
    assert_equal(pool, expected_pool, f"{h(site)} literal slot")
    assert_equal(u32(data, pool), expected_payload, f"{h(pool)} literal value")
    return pool


def thumb_blx_imm(data: bytes, site: int) -> int:
    first, second = struct.unpack("<HH", read(data, site, 4))
    if first & 0xF800 != 0xF000 or second & 0xD001 != 0xC000:
        raise ValueError(f"not an immediate Thumb BLX at {h(site)}")
    sign = (first >> 10) & 1
    i1 = 1 ^ (((second >> 13) & 1) ^ sign)
    i2 = 1 ^ (((second >> 11) & 1) ^ sign)
    delta = (sign << 24) | (i1 << 23) | (i2 << 22) | ((first & 1023) << 12) | ((second & 2046) << 1)
    if sign:
        delta -= 1 << 25
    return ((site + 4) & ~3) + delta


def copied_address(src: int, dst: int, length: int, addr: int, size: int) -> int:
    if not (size > 0 and length > 0 and dst <= addr and addr + size <= dst + length):
        raise ValueError("requested span not covered by copy")
    return src + (addr - dst)


def mov16_immediate(data: bytes, site: int) -> int:
    """Decode MOVW or MOV.W modified immediate into r0."""
    a, b = struct.unpack("<HH", read(data, site, 4))
    if a & 0xFBF0 == 0xF240 and (b >> 8) & 15 == 0:
        return ((a & 15) << 12) | (((a >> 10) & 1) << 11) | (((b >> 12) & 7) << 8) | (b & 255)
    if a & 0xFBFF == 0xF04F and (b >> 8) & 15 == 0:
        imm = (((a >> 10) & 1) << 11) | (((b >> 12) & 7) << 8) | (b & 255)
        if imm < 256:
            return imm
        if imm < 1024:
            raise ValueError(f"unsupported replicated immediate at {h(site)}")
        val, rot = 128 | (imm & 127), imm >> 7
        return ((val >> rot) | (val << (32 - rot))) & 0xFFFFFFFF
    raise ValueError(f"not a supported r0 immediate at {h(site)}")


def anchors(data: bytes):
    fixed = (
        (0x901FA7A0, "04eb8407 56f83700 80b3", "5×index, then scale 8 and require row word 0"),
        (0x901FA816, "641c 542c c1db", "84 rows"),
        (0x901FA924, "397a 0129 0fd0 0429 0dd0", "read byte at row +8; gates 1 and 4"),
        (0x901FA960, "f868 81b2 2046", "row +12 read then low16"),
        (0x900502A8, "c1f8e408", "adjacent table row 56 +36 runtime write"),
        (0x901FA746, "c1f8d408", "INFO table row 56 +20 runtime write"),
        (0x90021218, "022d 0446 17d0 012d 24d0", "service mode 2 or 1 bypasses the copy"),
        (0x90021228, "3846 2a46", "memcpy destination in r0, size in r2, source already in r1"),
        (0x90274BBC, "030052e3 1700009a 03c010e2", "copy enters alignment checks"),
        (0x90274BF0, "033011e2 c3ffff0a", "aligned source tail-branches to 0x90274B08"),
        (0x90274B14, "1850b1e8 202052e2 1850a0e8 1850b1e8 1850a0e8", "load from r1 and store to r0"),
    )
    records = []
    for adr, raw, desc in fixed:
        want = bytes.fromhex(raw)
        assert_equal(read(data, adr, len(want)), want, desc)
        records.append({"rom": h(adr), "file_offset": h(adr - BASE), "bytes": want.hex(), "observed": desc})
    return records


def verify(data: bytes) -> dict:
    if len(data) != SIZE or hashlib.sha256(data).hexdigest() != SHA256:
        raise ValueError("expected exact stock D3300 C1.02 decoded B component")
    instructions = anchors(data)
    copies = []
    for pc in range(0x9035302C, 0x903530A5, 0x18):
        src, dst, size = (arm_lit(data, pc + i * 4, i) for i in range(3))
        inst = u32(data, pc + 20)
        immediate = inst & 0xFFFFFF
        if immediate >= 1 << 23:
            immediate -= 1 << 24
        assert_equal(inst >> 24, 0xEB, "reset BL")
        assert_equal(pc + 28 + immediate * 4, 0x903532A0, "reset copy entrypoint")
        copies.append((pc + 20, src, dst, (size + 3) & ~3))
    covered = [h(pc) for pc, _, dst, n in copies if max(dst, RAM) < min(dst + n, RAM + SPAN)]
    assert_equal(covered, [], "reset copies do not overlap this RAM table")
    _, src, dst, span = copies[-1]
    assert_equal((src, dst, span), (0x916A739C, 0x1011D03C, 4), "nearby proven independent copy anchor")
    delta = src - dst
    plugin_table = 0x91521B00
    info = u32(data, plugin_table - 4)
    name = u32(data, info + 4)
    assert_equal(read(data, name, 21), b"18CJFBSServicePlugin\0", "plugin RTTI")
    assert_equal(u32(data, plugin_table), 0x90021209, "plugin virtual entry")
    src_pool = adjust_offset(data, 0x90021226, 0x9002135C, 0x915C70C0)
    dst_pool = adjust_offset(data, 0x90021222, 0x90021360, 0x1003CD60)
    size_pool = adjust_offset(data, 0x90021224, 0x90021364, 0xE02DC)
    source, dest, length = (u32(data, pool) for pool in (src_pool, dst_pool, size_pool))
    target = thumb_blx_imm(data, 0x9002122C)
    assert_equal(target, 0x90274BBC, "plugin copy helper")
    assert_equal((source + length, dest + length), (src, dst), "plugin copy meets reset copy")
    table = copied_address(source, dest, length, RAM, SPAN)
    assert_equal(table, RAM + delta, "copied INFO source agrees with neighboring reset transfer")
    assert_equal(table, 0x91691AEC, "fully backed INFO table in the CJFBS copy")

    refs = (
        (0x901FA79C, 0x901FAAE8, RAM),
        (0x901FA91A, 0x901FAAE8, RAM),
        (0x901FA744, 0x901FAAE8, RAM),
        (0x900502A6, 0x90050434, RAM + SPAN),
        (0x900502FC, 0x90050434, RAM + SPAN),
        (0x9005046C, 0x90050B44, RAM + SPAN),
    )
    validated_refs = []
    for site, pool, value in refs:
        adjust_offset(data, site, pool, value)
        validated_refs.append({"rom": h(site), "file_offset": h(site - BASE), "pool": h(pool), "value": h(value)})

    black_back = {5: (0x9005A7B6, 278), 9: (0x9005A7BC, 639), 10: (0x9005A7C2, 640),
                  32: (0x9005A7C8, 414), 46: (0x9005A7CE, 288), 47: (0x9005A7D4, 289),
                  83: (0x9005A7DA, 954)}
    witness, matches = [], []
    for idx, (site, expected) in black_back.items():
        got = mov16_immediate(data, site)
        assert_equal(got, expected, f"BlackBack predicate {idx}")
        probe = table + idx * STRIDE + RESOURCE_WORD
        info_value = u32(data, probe)
        assert_equal(info_value, expected if idx != 32 else 641, f"INFO candidate row {idx}")
        witness.append({
            "predicate": idx, "black_back_return_instruction": h(site), "black_back_value": got,
            "candidate_word_rom": h(probe), "candidate_word_file_offset": h(probe - BASE),
            "candidate_word": info_value, "agrees": got == info_value,
        })
        if got == info_value:
            matches.append((idx, got))

    # Find this independently derived six-number, 40-byte-stride fingerprint.
    # A match is content evidence only, not a proof of where the data was loaded.
    idx0, value0 = matches[0]
    pattern = struct.pack("<I", value0)
    hits = []
    start = 0
    while True:
        ptr = data.find(pattern, start)
        if ptr < 0:
            break
        start = ptr + 1
        candidate = BASE + ptr - idx0 * STRIDE - RESOURCE_WORD
        if candidate % 4 or candidate < BASE or candidate + SPAN > BASE + len(data):
            continue
        if all(u32(data, candidate + idx * STRIDE + RESOURCE_WORD) == val for idx, val in matches):
            hits.append(candidate)
    assert_equal(hits, [0x91681F3C] + [table + n * SPAN + (4 if n >= 4 else 0) for n in range(8)],
                 "aligned fingerprint locations")
    digest = hashlib.sha256(read(data, table, SPAN)).hexdigest()
    assert_equal(digest, "2b8af0ae435b124f053ba3e311ed9e4a037f00143a0b5023fc9ae41e8b6d13ae", "primary candidate block identity")
    same = [p for p in hits if hashlib.sha256(read(data, p, SPAN)).hexdigest() == digest]
    assert_equal(same, hits, "all nine matching layouts have identical block content")

    alternatives = []
    for _, rom, ram, _ in copies[0], copies[-2]:
        hypothetical = RAM + rom - ram
        observed = sum(u32(data, hypothetical + idx * STRIDE + RESOURCE_WORD) == val for idx, val in matches)
        assert_equal(observed, 0, "alternative reset offset fails fingerprint")
        alternatives.append({"rom": h(hypothetical), "fingerprint_matches": observed})
    return {
        "version": "Nikon D3300 B C1.02", "firmware_sha256": SHA256, "rom_base": h(BASE),
        "instructions": instructions, "literal_references": validated_refs, "independent_black_back_rows": witness,
        "runtime_table": {"start": h(RAM), "end_exclusive": h(RAM + SPAN), "rows": COUNT, "stride": STRIDE},
        "reset_copy_sites": [{"rom": h(pc), "src": h(s), "dst": h(d), "size": n} for pc, s, d, n in copies],
        "reset_copy_overlap": covered,
        "covering_service_copy": {"class": "CJFBSServicePlugin", "vtable": h(plugin_table), "slot": 0,
                                  "mode_gate": "r1 != 1 and r1 != 2",
                                  "call_rom": h(0x9002122C), "call_file_offset": h(0x9002122C - BASE),
                                  "target_rom": h(target), "src": h(source), "dst": h(dest), "size": length},
        "backing": {"rom": h(table), "file_offset": h(table - BASE), "derived_offset": h(delta),
                    "block_sha256": digest, "same_content_rom": list(map(h, same)),
                    "fingerprint_matches_rom": list(map(h, hits)), "alternatives": alternatives,
                    "status": "statically verified source on service-copy branch"},
        "runtime_write": "Predicate results populate selected INFO row words +20 and sibling row words +36; these stores are not the base-table initializer.",
        "not_proven": ["normal cold-start caller and service mode at this call",
                       "which selector is Lens not attached",
                       "whether this INFO view is the first visible frame on power-on"],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("firmware", type=Path)
    args = parser.parse_args()
    with args.firmware.open("rb") as f:
        data = f.read(SIZE + 1)
    try:
        print(json.dumps(verify(data), indent=2))
    except ValueError as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
