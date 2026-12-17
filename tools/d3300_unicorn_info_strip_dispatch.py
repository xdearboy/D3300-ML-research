"""Resolve and execute the INFO row-45 visibility command on an offline fixture."""
import struct

from d3300_info_table_evidence import adjust_offset, assert_equal, read, u32
from d3300_thumb_caption_probe import exact_image
from d3300_unicorn_caption_probe import run_cpu
from d3300_unicorn_info_descriptor import COPY, REGISTRY, origin, rt, stock_init
from d3300_unicorn_info_lcd_dispatch import RET, SP
from d3300_unicorn_info_lens_layout import fixture
from d3300_unicorn_info_lens_position import OWNER, PARENT
from d3300_unicorn_info_lens_widget import WIDGET
from d3300_unicorn_info_lens_writer import MODELS, fixed

ROW, TABLE, NAMES = 45, 0x100F58B4, 0x91022738
TEMPLATES = (0x1A3, 0x1A4, 0x238, 0x239, 0x23C, 0x23D)
COMMANDS, CACHE, TOUCHED, VIEW, GROUP, OBJECTS, BASE = (0x20030000+n*4096 for n in range(7))
TEXT_RECORD = 0x20027000
TEXT_COMMAND, HIDE_COMMAND = 0x03000005, 0x00800000
TEXT_CALLBACK = 0x9163E84C
VISIBILITY = 0x9163E258
DISPATCH = (
    (0x91637720, 0x91637780), (0x91637888, 0x916379E0), (0x91637B24, 0x91637B98),
    (0x916375E0, 0x91637628), (0x9163753C, 0x916375C4),
    (0x91637284, 0x9163731C), (0x91637378, 0x9163738C),
    (0x91634C4C, 0x91634CB8), (0x91634CD8, 0x91634CEC),
    (VISIBILITY, 0x9163E2A8), (0x91618E00, 0x91618E04), (0x91618DC0, 0x91618DC4),
    (0x91620974, 0x916209BA), (0x9162050C, 0x9162052C),
    (0x9162CE6C, 0x9162CEAC), (0x9162EAE0, 0x9162EAE4), (0x9162C406, 0x9162C40E),
)


def tables(data):
    exact_image(data)
    stock_init(data)
    adjust_offset(data, 0x900215AA, 0x90021638, TABLE)
    fixed(data, 0x900215AC, "1090", "boot stores +64")
    fixed(data, 0x9003E9B6, "206c3390", "registry +48 receives +64")
    assert_equal(u32(data, 0x91637BF0), 0x100E0028, "selector table")
    assert_equal(u32(data, 0x91637BF4), 0x100DDF68, "renderer table")
    for slot, pos, kind, ident, name in ((2, 0x90B8FDF6, 8, 158, b"TXT_Err_Popup"),
                                         (1, 0x90B8FF24, 6, 160, b"IMG_Err_Popup_base")):
        assert_equal((read(data, pos-12, 12), read(data, pos, len(name))),
                     (struct.pack("<3I", kind, ident, len(name)), name), "actual INFO asset header")
        assert_equal(read(data, u32(data, NAMES+slot*4), len(name)+1), name+b"\0", "name slot")
    for n in TEMPLATES:
        assert_equal(u32(data, u32(data, MODELS+n*44+40)), NAMES, "shared INFO names")
        root = u32(data, origin(TABLE+4*n, COPY))
        entries = u32(data, root+ROW*4)
        assert_equal(struct.unpack("<3I", read(data, entries, 12)), (0x9111013C, 0x91110240, 0),
                     "same text and background command banks")


def dispatch(data, command, widget, parent, owner, *, template=0x1A3):
    tables(data)
    text = command == TEXT_COMMAND
    assert_equal(command in (HIDE_COMMAND, TEXT_COMMAND) and template in TEMPLATES, True, "known row 45")
    root = u32(data, origin(TABLE+4*template, COPY))
    pair = u32(data, root+4*ROW)
    literals = ((0x91637BF0, 8), (0x91636EB4, 4), (0x91634D88, 4),
                (0x91618E04, 4), (0x91618DC4, 4))
    mem, windows = fixture(data, DISPATCH, literals)
    for start, count in ((0x100E0028, 56), (0x100DDF68, 36)):
        mem.map(start, read(data, origin(start, COPY), count), "r")
    mem.map(0x902BCB56, read(data, 0x902BCB56, 20), "x")
    windows += ((0x902BCB56, 0x902BCB6A),)
    for addr, count in ((MODELS+template*44, 44), (u32(data, MODELS+template*44+40), 8),
                        (root+4*ROW, 4), (pair, 12), (0x9111013C, 260), (0x91110240, 260)):
        mem.map(addr, read(data, addr, count), "r")
    # Warm widget lookup and a fresh dispatch cache; no synthetic guest instructions.
    mem.map(REGISTRY+40, struct.pack("<I", MODELS), "r")
    mem.map(REGISTRY+48, struct.pack("<I", TABLE), "r")
    mem.map(TABLE+4*template, read(data, origin(TABLE+4*template, COPY), 4), "r")
    mem.map(REGISTRY+68, bytes(4), "r")
    mem.map(COMMANDS-8, struct.pack("<HHI", template, ROW+1, COMMANDS), "r")
    mem.map(COMMANDS+12*ROW, struct.pack("<3I", command, TEXT_RECORD, 0), "r")
    mem.map(CACHE, bytes(60), "rw")
    mem.map(TOUCHED, bytes(3), "rw")
    view = bytearray(0x318)
    struct.pack_into("<II", view, 0x68, COMMANDS-8, 1)
    struct.pack_into("<II", view, 0x310, 1, GROUP)
    mem.map(VIEW, view, "r")
    mem.map(GROUP+0x91C, struct.pack("<I", OBJECTS), "r")
    mem.map(OBJECTS, struct.pack("<3I", 0, BASE, WIDGET), "r")
    # Only the type, id, visibility byte and parent link of the backing image are modeled.
    base = bytearray(113)
    struct.pack_into("<2I", base, 36, 6, 160)
    struct.pack_into("<I", base, 52, PARENT)
    base[112] = widget[112]  # Match the previous text visibility, not an observed LCD state.
    mem.map(BASE, base, "rw")
    mem.map(WIDGET, widget, "rw")
    mem.map(OWNER, owner, "rw")
    mem.map(PARENT, parent, "r")
    # Resolve the original non-override table. Resume after cache setup with a warm row index.
    regs = [0]*15
    regs[6:10] = 0, VIEW, template, REGISTRY
    regs[13:] = SP, RET
    cpu, arm, lookup = run_cpu(mem, regs, rt(0x91637720), rt(0x91637780), windows,
                               limit=60, thumb=False)
    regs[11] = cpu.reg_read(arm.UC_ARM_REG_R11)
    commands = struct.unpack("<I", cpu.mem_read(SP+0x2C, 4))[0]
    assert_equal((regs[11], commands), (root, COMMANDS), "native registry +48 table and payload list")
    for offset, value in ((0x2C, commands), (0x34, TOUCHED), (0x64, CACHE)):
        mem.write(SP+offset, 4, value, 0)
    regs[9] = ROW
    end = TEXT_CALLBACK if text else 0x9163787C
    cpu, arm, trace = run_cpu(mem, regs, rt(0x91637888), rt(end), windows, limit=1200, thumb=False)
    slot = struct.unpack("<I", cpu.mem_read(SP+0x3C, 4))[0]
    assert_equal(slot, 1 if text else 12, "native command selection")
    result = bytes(cpu.mem_read(WIDGET, len(widget)))
    if text:
        target = cpu.reg_read(arm.UC_ARM_REG_R1)
        record = cpu.reg_read(arm.UC_ARM_REG_R2)
        assert_equal((target, struct.unpack("<3I", cpu.mem_read(record, 12))),
                     (WIDGET, (TEXT_RECORD, 0xFF000000, 0)), "stock text callback arguments")
    else:
        assert_equal((trace.count(rt(0x91620974)), cpu.mem_read(OWNER+56, 1)[0]),
                     (2*widget[112], widget[112]), "visibility changed only for previously visible objects")
        expected = bytearray(widget)
        expected[112] = 0
        assert_equal((trace.count(rt(VISIBILITY)), result, cpu.mem_read(BASE+112, 1)[0]),
                     (2, bytes(expected), 0), "both visibility callbacks hide; caption data preserved")
    return result, {"slot": slot, "steps": len(lookup)+len(trace), "hide_calls": trace.count(rt(0x91620974)),
                    "visibility_callbacks": trace.count(rt(VISIBILITY))}
