#!/usr/bin/env python3
"""Reproduce C1.02 INFO caption enqueue/dispatch evidence without running firmware."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from d3300_info_boot_path import loc, rtti, tbb, thumb_branch, words
from d3300_info_table_evidence import SHA256, SIZE, adjust_offset, assert_equal, h, read, u32


def verify(data: bytes) -> dict:
    if len(data) != SIZE or hashlib.sha256(data).hexdigest() != SHA256:
        raise ValueError("expected exact stock D3300 C1.02 decoded B component")

    def fixed(pc: int, code: str, meaning: str) -> dict:
        raw = bytes.fromhex(code)
        assert_equal(read(data, pc, len(raw)), raw, meaning)
        return {**loc(pc), "bytes": raw.hex(), "observed": meaning}

    def jump(pc: int, target: int, meaning: str) -> dict:
        assert_equal(thumb_branch(data, pc), target, meaning)
        return {**loc(pc), "target": loc(target), "observed": meaning}

    def choice(table_pc: int, index: int, target: int) -> dict:
        assert_equal(tbb(data, table_pc, index), target, "tabular dispatch")
        return {**loc(table_pc), "index": index, "target": loc(target)}

    refs = []
    for pc, pool, value, label in (
        (0x900E8BA4, 0x900E8BBC, 0x10342B88, "CGUICEntry singleton accessor"),
        (0x900E8BA8, 0x900E8BBC, 0x10342B88, "initializer constructs the same entry"),
        (0x9003E6F0, 0x9003EAF0, 0x91515E84, "CGUICEntry vtable"),
        (0x9003E714, 0x9003EAF4, 0x900EEA05, "three embedded CGUICView objects"),
        (0x900EE90A, 0x900EED08, 0x9154AEC4, "CGUICView default table descriptor"),
        (0x900EE938, 0x900EED14, 0x9012EBC1, "three CGUICChildView objects per parent"),
        (0x9012EB4A, 0x9012EF28, 0x91519B60, "CGUICChildView default table descriptor"),
        (0x9012EB50, 0x9012EF30, 0x91519B3C, "secondary callback interface written at +4"),
        (0x9012ED4E, 0x9012EF3C, 0x0006340B, "child +0x38 command"),
        (0x9012ED50, 0x9012EF40, 0x60000034, "GUI service identifier"),
        (0x9012EE7E, 0x9012EF3C, 0x0006340B, "child +0x3C command base"),
        (0x9012EE86, 0x9012EF40, 0x60000034, "same GUI service identifier"),
        (0x900EE306, 0x900EE6DC, 0x00063410, "GUI task high/low split"),
        (0x900EE31A, 0x900EE6E0, 0xFFF9CC00, "subtract 0x00063400 for low commands"),
        (0x902BCCAC, 0x902BCCBC, 0x1038512C, "surface-path callback table (runtime)"),
        (0x9012F6CA, 0x9012F7F4, 0x20063412, "separate +0x3C handler completion record"),
        (0x9012F6CC, 0x9012F7F8, 0x60000034, "completion record service identifier"),
    ):
        adjust_offset(data, pc, pool, value)
        refs.append({**loc(pc), "literal": loc(pool), "value": h(value), "observed": label})

    base_command = u32(data, 0x9012EF3C)
    high_split = u32(data, 0x900EE6DC)
    low_index = (base_command + u32(data, 0x900EE6E0)) & 0xFFFFFFFF
    high_index = base_command + 10 - high_split - 3
    assert_equal((low_index, high_index), (11, 2), "request command routing arithmetic")
    return {
        "format": 1, "artifact": {"size": SIZE, "sha256": SHA256},
        "classes": [
            rtti(data, 0x91515E84, "CGUICEntry", {0x10: 0x9003EA9C, 0x1C: 0x9003EE14}),
            rtti(data, 0x9154ADC8, "CGUICView", {0x34: 0x900EEAE6, 0x58: 0x900EF71E}),
            rtti(data, 0x91519AC4, "CGUICChildView", {0x38: 0x9012EC60, 0x3C: 0x9012ED8A}),
            rtti(data, 0x9154AD48, "CGUICTask", {0x10: 0x900EE2FC}),
        ],
        "tables": [
            words(data, 0x9154AEC4, (0x9154ADC8,), "CGUICView primary table via default constructor"),
            words(data, 0x91519B60, (0x91519AC4,), "CGUICChildView primary table via default constructor"),
            words(data, 0x91519B4C, (0x9012F4F3, 0x9012F6F1), "callback interface +0x10 and +0x14"),
        ],
        "literals": refs,
        "dispatch": [choice(0x9003EE1C, 0, 0x9003EE26),
                     choice(0x900EE322, low_index, 0x900EE508),
                     choice(0x900EE344, high_index, 0x900EE516)],
        "calls": [
            jump(0x900E8BAC, 0x9003E6F0, "construct singleton CGUICEntry"),
            jump(0x900EEA06, 0x900EE904, "CGUICView zero-VTT constructor wrapper"),
            jump(0x9012EBC2, 0x9012EB44, "CGUICChildView zero-VTT constructor wrapper"),
            jump(0x901FAFD4, 0x900E8BA4, "ordinary INFO obtains CGUICEntry singleton"),
            jump(0x901FA624, 0x90263C4A, "resource ID stored in payload word 0"),
            jump(0x900EE508, 0x900EE696, "0x0006340B queue handler"),
            jump(0x900EE516, 0x900EE6B6, "0x00063415 queue handler"),
            jump(0x9012F4F4, 0x9012F30E, "secondary +0x10 thunk restores primary object"),
            jump(0x9012F6F2, 0x9012F4F6, "secondary +0x14 thunk restores primary object"),
            jump(0x9012F450, 0x9012B308, "ordinary child handler's mode-4 surface request"),
            jump(0x9012F61E, 0x9012B308, "alternate child handler's mode-4 surface request"),
            jump(0x9012B37C, 0x902BCCAC, "surface publication invokes registered callback if available"),
        ],
        "instructions": [
            fixed(0x9003E718, "0830 4ff4d862 37f27bfd", "construct array at entry +88, stride 1728"),
            fixed(0x9003EE26, "5830 01e0", "index zero returns CGUICView at +88 after state checks"),
            fixed(0x900EE910, "0025 0a68 fe4b 0260", "store primary-vtable word from descriptor"),
            fixed(0x900EE93A, "0323 0830 4ff4d872 87f169fc", "child array at +244, stride 432, count 3"),
            fixed(0x9012EB52, "0a68 0260 52f8402c c968 8150 4360", "bind primary and +4 callback interface"),
            fixed(0x901FAFE6, "2868 0021 c269 2846 9047 0028 2063", "store CGUICEntry +0x1C result at INFO +0x30"),
            fixed(0x901FA672, "206b 0168 896d 8847 a063", "fetch caption child from CGUICView +0x58"),
            fixed(0x900EF74A, "032c 07d0 04ebc400 00eb4000 05eb0010 f430",
                  "return selected CGUICChildView from the 3-element array"),
            fixed(0x901FA68A, "01d0 ca6b 00e0 8a6b 6946 9047 b842 09d1",
                  "renderer chooses child slot +0x3C or +0x38, then checks enqueue result"),
            fixed(0x9012ECDE, "3168 1822 07f15400 3960", "standard child copies resource word to queued payload"),
            fixed(0x9012EE06, "3168 1822 07f15400 3960", "alternate child copies the same resource word"),
            fixed(0x9012ED4C, "221d 7b4b 7b4f 00e0", "ordinary command carries child +4 and type 0x0006340B"),
            fixed(0x9012ED5C, "c1e90036 c1e90267 c0e90025", "command, service, callback +16 and payload +20"),
            fixed(0x9012ED70, "9047 4045 05d0", "standard path accepts only successful port enqueue"),
            fixed(0x9012EE7E, "2f4b 221d 1d99 0a33 2e4f", "alternate command adds 10 and carries the same interface"),
            fixed(0x9012EE8C, "c1e90036 c1e90267 c0e90025", "same callback/payload field layout"),
            fixed(0x9012EEC6, "9047 4746 b842 0ed0", "alternate path also checks port enqueue"),
            fixed(0x900EE302, "0968 0446 f54a 88b0 4ff00008 06f11005", "incoming command and packed payload +16"),
            fixed(0x900EE6A4, "6868 0168 0968 8847 0146 2868 0268 1269",
                  "resolve packed +20 buffer and invoke callback +0x10"),
            fixed(0x900EE6C4, "6868 0168 0968 8847 0146 2868 0268 5269",
                  "resolve same buffer and invoke callback +0x14"),
            fixed(0x9012F34A, "2068 2c90 05f11400", "ordinary body keeps resource word"),
            fixed(0x9012F530, "2068 3790 05f11400", "alternate body keeps resource word"),
            fixed(0x9012F6DE, "9047 a042 03d0", "alternate completion enqueues independently of original return"),
            fixed(0x902BCCAE, "d2f89420 002a 00d0 1047", "runtime callback, not statically guaranteed frame scanout"),
        ],
        "scope": {
            "verified": "Conditional INFO caption request carries its resource into the GUI task and callback.",
            "not_scanout": "The originating widget returns port enqueue success before the task processes it.",
            "limits": ["Runtime callback installation, task ordering and LCD-visible first frame are not proven.",
                       "0x20063412 is a separate completion record, not an observed LCD-vblank acknowledgement.",
                       "The independent mode-9 LCD control transaction is not an ordinary caption request."],
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("firmware", type=Path)
    args = parser.parse_args()
    with args.firmware.open("rb") as file:
        try:
            print(json.dumps(verify(file.read(SIZE + 1)), indent=2))
        except ValueError as exc:
            parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
