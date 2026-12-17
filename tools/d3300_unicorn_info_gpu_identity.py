#!/usr/bin/env python3
"""Identify the stock C1.02 B OpenVG implementation, not a physical GPU."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from d3300_info_table_evidence import SHA256, SIZE, arm_lit, assert_equal, h, read, u32
from d3300_thumb_caption_probe import Memory, ProbeFault, WALL_SECONDS, exact_image
from d3300_unicorn_caption_probe import run_cpu
from d3300_unicorn_info_descriptor import COPY, RET, origin, rt
from d3300_unicorn_info_lcd_dispatch import arm_jump

ENTRY, DISPATCH, LITERALS = 0x91627540, 0x9161EFEC, 0x9161F258
CODE = ((ENTRY, ENTRY + 4), (DISPATCH, 0x9161F024))
LIMIT = 16
# OpenVG 1.1 §15.3.2. These are assertions on the result, not VM inputs.
EXPECTED = (
    ("VG_VENDOR", "TAKUMI Corporation"),
    ("VG_RENDERER", "GV330"),
    ("VG_VERSION", "1.1"),
    ("VG_EXTENSIONS", ""),
)


class ReadLog(Memory):
    def __init__(self):
        super().__init__()
        self.loads = []

    def access(self, address, size, mode, pc):
        result = super().access(address, size, mode, pc)
        if mode == "r":
            self.loads.append((pc, address, size))
        return result


def cstring(data: bytes, pointer: int) -> tuple[int, str]:
    """Resolve the returned pointer through the existing startup copy only."""
    address = origin(pointer, COPY)
    available = min(32, COPY[0] + COPY[2] - address)
    text, nul, _ = read(data, address, available).partition(b"\0")
    if not nul:
        raise ProbeFault("unterminated OpenVG string in the bounded copy")
    return address, text.decode("ascii")


def query(data: bytes, selector: int) -> dict:
    memory = ReadLog()
    windows = tuple((rt(a), rt(b)) for a, b in CODE)
    for begin, end in CODE:
        memory.map(rt(begin), read(data, begin, end - begin), "x")
    memory.map(rt(LITERALS), read(data, LITERALS, 16), "r")
    # r0 is the only argument. lr points to the host stop PC. No stack,
    # context, status register, returning string or output buffer is seeded.
    cpu, arm, trace = run_cpu(memory, [selector] + [0] * 13 + [RET], rt(ENTRY),
                              RET, windows, limit=LIMIT, thumb=False)
    assert_equal(trace[:2], [rt(ENTRY), rt(DISPATCH)], "actual A32 tail branch")
    result = cpu.reg_read(arm.UC_ARM_REG_R0)
    row = {"selector": hex(selector), "instructions": len(trace), "pointer": h(result)}
    if not result:
        assert_equal(memory.loads, [], "invalid selector read no literal")
        return row
    assert_equal(len(memory.loads), 1, "one read of one pointer")
    pc, slot, size = memory.loads[0]
    assert_equal(size, 4, "word load")
    assert_equal(slot, rt(LITERALS) + 4 * (selector - 0x2300), "selector-specific slot")
    literal = origin(slot, COPY)
    assert_equal(result, u32(data, literal), "returned the exact loaded pointer")
    address, text = cstring(data, result)
    return {**row, "load_rom": h(origin(pc, COPY)), "literal_rom": h(literal),
            "string_rom": h(address), "value": text}


def context_links(data: bytes) -> dict:
    """Independent static cross-check; none of these calls are executed."""
    # The neighboring hardware query, init and flush wrappers use the
    # same API state anchor. The string dispatcher itself is context-free.
    site = 0x916274C0
    op = u32(data, site)
    assert_equal(op >> 12, 0xE51F5, "LDR r5, [pc, -imm]")
    anchor = u32(data, site + 8 - (op & 4095))
    assert_equal((anchor, arm_lit(data, 0x9162353C, 4), arm_lit(data, 0x916235A8, 4)),
                 (0x101273F4,) * 3, "query, init and flush state")
    links = (
        (0x916274F4, 0x9161EFE4), (0x91627518, 0x9161EFDC),
        (0x91623554, 0x9161F024), (0x9161F06C, 0x9164F6D0),
        (0x9165D06C, 0x9165A96C), (0x9165A978, 0x916235A4),
        (0x916235B8, 0x9161B72C), (0x9161B73C, 0x9161F48C),
    )
    for source, target in links:
        arm_jump(data, source, target)
    return {"shared_anchor": h(anchor), "branch_targets": {h(a): h(b) for a, b in links}}


def verify(data: bytes) -> dict:
    exact_image(data)
    links = context_links(data)
    rows = {}
    for selector, (name, expected) in enumerate(EXPECTED, 0x2300):
        row = query(data, selector)
        assert_equal(row.get("value"), expected, name)
        rows[name] = row
    controls = [query(data, selector) for selector in (0x22FF, 0x2304)]
    for row in controls:
        assert_equal(row["pointer"], h(0), "invalid selector returns NULL")
    return {
        "image": {"size": SIZE, "sha256": SHA256},
        "entry_rom": h(ENTRY), "dispatch_rom": h(DISPATCH),
        "queries": rows, "invalid_selectors": controls, "static_only": links,
        "caps_per_query": {"instructions": LIMIT, "seconds": WALL_SECONDS},
        "limits": "Isolated stock API identity only. Not a physical GPU probe, command decoder or IRQ model.",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("component", type=Path)
    args = parser.parse_args()
    with args.component.open("rb") as stream:
        report = verify(stream.read(SIZE + 1))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
