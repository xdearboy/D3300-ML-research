#!/usr/bin/env python3
"""Resolve and replay the stock ordinary INFO base scene, distinct from child popups."""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
from pathlib import Path

from d3300_info_boot_path import loc, rtti
from d3300_info_table_evidence import SHA256, SIZE, adjust_offset, assert_equal, h, read, u32
from d3300_thumb_caption_probe import ProbeFault, WALL_SECONDS, exact_image
from d3300_unicorn_caption_probe import run_cpu
from d3300_unicorn_info_background import address, script
from d3300_unicorn_info_descriptor import DESCRIPTORS, descriptor, rt
from d3300_unicorn_info_gpu_source import registers
from d3300_unicorn_info_lcd_dispatch import RET, make, thumb_jump

DESC_ID = 98
DESC = DESCRIPTORS + 20 * DESC_ID
LAYOUTS = 0x9102A814
OBJ, PROPERTY_RECORDS = 0x20002000, 0x20004000
NAME, WARNING, ISO = b"ScrPSD_Screen", b"TXT_Err_Popup", b"GR_G_ISO"
LIMIT = 256


def label(data, pointer):
    name = read(data, pointer, 40).split(b"\0", 1)[0]
    return name.decode("ascii")


def templates(data, group, phase=0):
    _, _, stream = address(phase, data, group)
    items = []
    for row in script(data, stream):
        if int(row["opcode"], 16) != 0x0B:
            continue
        index = int(row["payload"], 16)
        entry = LAYOUTS + index * 44
        metadata = u32(data, entry+40)
        items.append({"template_id": index, "template": loc(entry), "metadata": loc(metadata),
                      "name_at": loc(u32(data, metadata+24)), "name": label(data, u32(data, metadata+24))})
    return {"stream": loc(stream), "items": items}


def state_rows(data, state_index):
    state = u32(data, DESC+8) + 16*state_index
    group, selection = struct.unpack("<2I", read(data, state, 8))
    assert_equal(group, 0, "base scene uses a property-selected graphics group")
    prop, count, table = struct.unpack("<HHI", read(data, selection, 8))
    assert_equal((prop, count), (513 if state_index in (1, 2, 5) else 512, 3), "base property header")
    return state, selection, prop, table, struct.unpack("<"+"IHH"*count, read(data, table, 8*count))


def pick(data, state_index, value, unselected):
    state, selector, property_id, data_table, _ = state_rows(data, state_index)
    mapped = ((0x91632BCC, 0x91632C48), (0x91635154, 0x916351A4))
    code = tuple((rt(lo), rt(hi)) for lo, hi in mapped)
    memory = make(data, (), ())
    for a, b in mapped:
        memory.map(rt(a), read(data, a, b-a), "x")
    for a, n in ((DESC, 20), (state, 16), (selector, 8), (data_table, 24), (u32(data, DESC), 8)):
        memory.map(a, read(data, a, n), "r")
    prop_index = (513, 512).index(property_id)
    entries = [unselected, unselected]
    entries[prop_index] = value
    memory.map(PROPERTY_RECORDS, b"".join(struct.pack("<4x12xI8x", v) for v in entries), "r")
    obj = bytearray(632)
    struct.pack_into("<3I", obj, 0, DESC, DESC_ID, state)
    struct.pack_into("<I", obj, 628, PROPERTY_RECORDS)
    memory.map(OBJ, obj, "r")
    cpu, arm, trace = run_cpu(memory, registers(OBJ, thumb=False), rt(mapped[0][0]), RET,
                              code, thumb=False, limit=LIMIT)
    return cpu.reg_read(arm.UC_ARM_REG_R0), len(trace)


def verify(data):
    exact_image(data)
    assert_equal(read(data, 0x901FB010, 4).hex(), "62210aa8", "base descriptor 98 is the view payload")
    thumb_jump(data, 0x901FB014, 0x9025B804)
    assert_equal(read(data, 0x9025B804, 4).hex(), "01607047", "write descriptor to payload +0")
    assert_equal(read(data, 0x901FB1AC, 10).hex(), "0aa90068476b0398b847", "view consumes descriptor at +0x34")
    view = rtti(data, 0x9154ADC8, "CGUICView", {0x34: 0x900EEAE6})
    assert_equal(read(data, 0x900EEB4E, 4).hex(), "31683960", "copies descriptor to asynchronous payload")
    thumb_jump(data, 0x901FB220, 0x901FAB78)
    adjust_offset(data, 0x900215A2, 0x90021630, LAYOUTS)
    assert_equal(read(data, 0x9003E9AE, 4).hex(), "a06a3190", "template table flows to registry +40")
    assert_equal(u32(data, 0x91634D88), 0x103851C8, "native template table registry")
    assert_equal(read(data, 0x916340D4, 4).hex(), "2860b1e5", "draw constructor reads registry +40")
    assert_equal(read(data, u32(data, DESC), 8).hex(), "0102000000020000", "stock property ordering")
    assert_equal((u32(data, DESC+8), u32(data, DESC+28)), (0x9124983C, 0x912498AC),
                 "descriptor has exactly seven 16-byte state records")
    state = u32(data, DESC+8)
    sequence = struct.unpack("<4H", read(data, u32(data, state+8), 8))
    assert_equal((read(data, u32(data, state+12), 2).hex(), sequence),
                 ("0004", (0x23, 0x25, 0xEC, 0xE005)), "stock initial event")
    effects, groups = [], set()
    for state_index in range(1, 7):
        at, sel, prop, table, raw = state_rows(data, state_index)
        rows = []
        for i in range(3):
            value, group, pad = raw[3*i:3*i+3]
            assert_equal(pad, 0, "selector padding is not part of group")
            groups.add(group)
            result, n = pick(data, state_index, value, 0)
            assert_equal(result, group, "original selector returns the stored group")
            rows.append({"value": h(value), "group": h(group), "instructions": n})
        default, n = pick(data, state_index, 0, raw[0])
        assert_equal(default, 0, "a value only in the other property must not activate the group")
        effects.append({"state": state_index, "state_at": loc(at), "selector": loc(sel),
                        "property": prop, "table": loc(table), "replays": rows, "wrong_property_steps": n})
    scenes = {}
    for group in sorted(groups):
        phase = templates(data, group)
        assert_equal([r["name"] for r in phase["items"]], [NAME.decode(), "Screen01"], "authentic base scene names")
        entry = int(phase["items"][0]["template"]["rom"], 16)
        assert_equal((u32(data, entry), u32(data, entry+4)), (0x90B8D816, 0x136AD),
                     "all examined variants use the same actual PSD asset")
        scenes[h(group)] = phase
    child = templates(data, descriptor(data, 278, 1, 2)["group"])
    assert_equal([r["name"] for r in child["items"]], ["ScrPopUp"], "child geometry is not base INFO")
    printable = {}
    for at, name in ((0x90B8FDF6, WARNING), (0x90B8E6CB, ISO)):
        assert_equal(u32(data, at-4), len(name), "length-prefixed draw-object name")
        assert_equal(read(data, at, len(name)), name, "named warning/ISO object")
        printable[h(at)] = name.decode()
    return {"image": {"size": SIZE, "sha256": SHA256}, "view": view,
            "descriptor": {"id": DESC_ID, **loc(DESC), "words": list(map(h, sequence))},
            "selector": {"origin": loc(0x91632BCC), "ram": h(rt(0x91632BCC)), "cases": effects},
            "scenes": scenes, "previous_child": child,
            "main_asset": {**loc(0x90B8D816), "size": 0x136AD,
                           "sha256": hashlib.sha256(read(data, 0x90B8D816, 0x136AD)).hexdigest(),
                           "object_names": printable},
            "caps": {"instructions": LIMIT, "seconds": WALL_SECONDS},
            "limits": "Actual initialized descriptor and warm A32 selection over supplied property values. "
                      "No stock writer for the footer phrase, cold property ordering, GPU pixels, or LCD claim."}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("firmware", type=Path)
    args = cli.parse_args()
    with args.firmware.open("rb") as file:
        try:
            print(json.dumps(verify(file.read(SIZE+1)), indent=2))
        except (ValueError, ProbeFault) as exc:
            cli.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
