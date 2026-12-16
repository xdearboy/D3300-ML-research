#!/usr/bin/env python3
"""Verify selected stock C1.02 B text IDs and their known, non-INFO callers."""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
from pathlib import Path
from typing import Callable

from d3300_info_boot_path import loc, rtti, thumb_branch
from d3300_info_table_evidence import (
    BASE, COUNT, RESOURCE_WORD, SHA256, SIZE, STRIDE, adjust_offset, assert_equal, read, u32,
)


INDEX_PTRS = 0x90914F9C
DATA_PTRS = 0x9091502C
LOCALE_SELECTORS = 0x91429318
CODE_UNITS = 0x90646ADE
LANGUAGES, OFFSET_COUNT = 36, 1455
INFO_TABLE = 0x91691AEC


def decode_units(encoded: bytes, unit_at: Callable[[int], int]) -> str:
    """Recreate the stock table's 7/15-bit indices to UTF-16 code units."""
    i = 0
    result = bytearray()
    while i < len(encoded):
        symbol = encoded[i]
        i += 1
        if symbol & 0x80:
            if i == len(encoded):
                raise ValueError("truncated two-byte text index")
            symbol = ((symbol & 0x7F) << 8) | encoded[i]
            i += 1
        result.extend(struct.pack("<H", unit_at(symbol)))
    return result.decode("utf-16le", errors="strict")


def read_layout(data: bytes, index: int) -> tuple[int, int, tuple[int, ...]]:
    if not 0 <= index < LANGUAGES:
        raise ValueError("unsupported text-table index")
    offsets_at = u32(data, INDEX_PTRS + index * 4)
    text_at = u32(data, DATA_PTRS + index * 4)
    assert_equal(text_at - offsets_at, OFFSET_COUNT * 4, "offset-table byte span")
    offsets = struct.unpack(f"<{OFFSET_COUNT}I", read(data, offsets_at, OFFSET_COUNT * 4))
    if offsets[0] != 0 or any(a >= b for a, b in zip(offsets, offsets[1:])):
        raise ValueError("locale offsets must strictly increase from zero")
    end = text_at + offsets[-1]
    bound = u32(data, INDEX_PTRS + (index + 1) * 4) if index + 1 < LANGUAGES else BASE + len(data)
    if end > bound:
        raise ValueError("locale payload spills beyond its region")
    read(data, text_at, offsets[-1])
    return offsets_at, text_at, offsets


def verify(data: bytes) -> dict:
    if len(data) != SIZE or hashlib.sha256(data).hexdigest() != SHA256:
        raise ValueError("expected exact stock D3300 C1.02 decoded B component")
    refs = (
        (0x90165AEE, 0x90165BD4, LOCALE_SELECTORS, "locale selector lookup"),
        (0x90165AFE, 0x90165BE8, INDEX_PTRS, "offsets array pointers"),
        (0x90165B00, 0x90165BEC, DATA_PTRS, "encoded text array pointers"),
        (0x9016595C, 0x90165BD0, CODE_UNITS, "index-to-code-unit table"),
    )
    literal_refs = []
    for pc, pool, value, meaning in refs:
        adjust_offset(data, pc, pool, value)
        literal_refs.append({**loc(pc), "pool": loc(pool), "value": loc(value), "observed": meaning})
    def fixed(pc: int, code: str, meaning: str) -> dict:
        raw = bytes.fromhex(code)
        assert_equal(read(data, pc, len(raw)), raw, meaning)
        return {**loc(pc), "bytes": raw.hex(), "observed": meaning}

    def jump(pc: int, target: int, meaning: str) -> dict:
        assert_equal(thumb_branch(data, pc), target, meaning)
        return {**loc(pc), "target": loc(target), "observed": meaning}

    selectors = tuple(u32(data, LOCALE_SELECTORS + 4 * j) for j in range(LANGUAGES))
    assert_equal(sorted(selectors), list(range(LANGUAGES)), "locale selector permutation")
    assert_equal(DATA_PTRS - INDEX_PTRS, LANGUAGES * 4, "offset-array slot count")
    layouts = [read_layout(data, j) for j in range(LANGUAGES)]
    captions = []
    for name, selector, index, lens_warning in (
        ("en", 3, 1, "Lens not attached"),
        ("ru", 15, 11, "Объектив не присоединен"),
    ):
        assert_equal(selectors[selector], index, "locale-to-array mapping")
        offsets_at, text_at, offsets = layouts[index]
        for resource in (149, 150, 151, 217):
            start, end = offsets[resource:resource + 2]
            encoded = read(data, text_at + start, end - start)
            text = decode_units(
                encoded, lambda n: struct.unpack("<H", read(data, CODE_UNITS + n * 2, 2))[0],
            )
            if resource == 150:
                assert_equal(text, lens_warning, f"{name} lens warning")
            if resource == 217:
                expected_prefix = {"en": "Before taking photos,", "ru": "Перед началом фотосъемки"}[name]
                if not text.startswith(expected_prefix) or text == lens_warning:
                    raise ValueError("retracted-lens warning must be a distinct asset")
            captions.append({
                "language": name, "decoder_selector": selector, "table_index": index,
                "id": resource, "offset_table": loc(offsets_at), "offset_words": loc(offsets_at + 4 * resource),
                "data_table": loc(text_at), "payload": loc(text_at + start), "offsets": [start, end],
                "utf8_sha256": hashlib.sha256(text.encode()).hexdigest(),
                **({"text": text} if resource == 150 else {}),
            })

    ids = {u32(data, INFO_TABLE + j * STRIDE + RESOURCE_WORD) & 0xFFFF for j in range(COUNT)}
    assert_equal(ids & {150, 217}, set(), "neither warning is present in recovered INFO +12 rows")
    return {
        "format": 1, "artifact": {"size": SIZE, "sha256": SHA256, "rom_base": loc(BASE)["rom"]},
        "localizer": rtti(data, 0x9154AD70, "CGUICText", {12: 0x90165AE8}),
        "layout": {"tables": LANGUAGES, "offsets": OFFSET_COUNT, "complete_ids": [0, OFFSET_COUNT - 2],
                   "selector_array": loc(LOCALE_SELECTORS)},
        "literal_refs": literal_refs,
        "captions": captions,
        "info_table": {**loc(INFO_TABLE), "rows": COUNT, "stride": STRIDE,
                       "id_offset": RESOURCE_WORD, "excluded_ids": [150, 217]},
        "verified_non_info_owners": [
            rtti(data, 0x915206C4, "CPLAYPlayingMovie", {0x48: 0x901F8D7A, 0x50: 0x901F8E30}),
            rtti(data, 0x91533708, "CMENUPhotoCusPicDelView", {0x12C: 0x900619C0}),
        ],
        "instructions": [
            fixed(0x90165AEC, "0e46", "save input resource ID from r1"),
            fixed(0x90165AFA, "51f82250", "r5 indexes the locale selector array with r2"),
            fixed(0x90165B02, "51f82510 52f82520 51f826c0 cb58 02eb0c01 a3eb0c02",
                  "pick two localized tables; use offset[id] and offset[id+1] to get the input span"),
            fixed(0x90165964, "18f80360 5fea066e 08d5 08eb030e 06f07f06 5b1c 9ef801e0 4eea0626",
                  "on high bit set, consume second byte and form 15-bit index"),
            fixed(0x90165986, "37f81660 2ef81460", "16-bit lookup and store"),
            fixed(0x901F8D92, "032e 24d0", "movie callback compares selector 3"),
            fixed(0x901F8DE0, "0022 9621", "movie slot +0x48 chooses resource 150"),
            fixed(0x901F8E44, "0329 27d0", "second movie callback compares selector 3"),
            fixed(0x901F8E98, "0022 9621", "movie slot +0x50 chooses resource 150"),
            fixed(0x90061B10, "0020 0246 0090 9621 4ff4c873 2046", "menu path chooses resource 150"),
            fixed(0x90255772, "4146 6846", "menu renderer preserves resource in r8 and forwards it"),
            fixed(0x90263C4A, "0160 7047", "word setter records resource ID at payload +0"),
            fixed(0x9025577A, "206b 0168 ca6b 6946 9047", "menu renderer submits payload to widget +0x3C"),
            fixed(0x90091DD8, "d925", "independent branch uses resource 217, not 150"),
            fixed(0x90091E58, "d4f8d800 0168 8a6b 6946 9047", "separate path submits payload to widget +0x38"),
        ],
        "branches": [
            jump(0x90165B1E, 0x90165904, "indexed payload goes to text decoder"),
            jump(0x901F8DE4, 0x901F8E1A, "movie warning branch"),
            jump(0x901F8E1A, 0x901F856E, "movie warning handler"),
            jump(0x901F8E9C, 0x901F8EC6, "second movie warning branch"),
            jump(0x901F8EC6, 0x901F856E, "same movie warning handler"),
            jump(0x90061B1E, 0x90255700, "menu warning renderer"),
            jump(0x90255776, 0x90263C4A, "write the menu resource ID to the payload"),
            jump(0x90091DE4, 0x90263C4A, "write distinct folded-lens resource ID to the payload"),
        ],
        "limits": [
            "The table has other locales; only these selected resources in English/Russian were classified.",
            "Static menu/movie references do not establish the ISO INFO footer consumer.",
            "The INFO +12 comparison does not exclude other tables or a resource computed at runtime.",
            "Physical first frame, device ordering and A-to-B transport are not established.",
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("firmware", type=Path)
    args = parser.parse_args()
    with args.firmware.open("rb") as file:
        try:
            print(json.dumps(verify(file.read(SIZE + 1)), ensure_ascii=False, indent=2))
        except ValueError as exc:
            parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
