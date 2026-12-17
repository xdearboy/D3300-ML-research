#!/usr/bin/env python3
"""Verify C1.02 INFO lifecycle dispatch with bounded host fixtures, not a camera boot."""
from __future__ import annotations

import argparse
import json
import struct
from pathlib import Path

from d3300_info_boot_path import rtti
from d3300_info_overlay_gate import StartupOverlay
from d3300_info_table_evidence import SIZE, adjust_offset, assert_equal, h, read, u32
from d3300_thumb_caption_probe import ProbeFault, exact_image
from d3300_unicorn_caption_probe import run_cpu
from d3300_unicorn_info_lcd_dispatch import OK, RET, SP, make, tbb, thumb_jump

VIEW, MODEL, CTRL, LIST, NODE, RECORD, NESTED, MSG, PORT, VT = (
    0x20002000, 0x20002400, 0x20002600, 0x20002800, 0x20002900, 0x20002A00,
    0x20002B00, 0x20002C00, 0x20002D00, 0x20003000,
)
INFO_VT, CTRL_VT, MODEL_VT = 0x91519194, 0x9151CB48, 0x9151EAC0
DISPLAY_CONFIG, SERVICE = 0x10366634, 0x103C92DC
ENTRY, SETUP = 0x901FB3DE, 0x901FAE80
INBOUND, EVENT, EVENT_PACKET = 0x90032DFA, 71, 0x10010401
LCD_REQUEST = 0x20062A0C
PORT_KIND = 0x6000002A
LCD_DEV, LCD_TASK, DISPLAY_LIST, QUEUE, ACK_BUFFER = (
    0x20004000, 0x20004100, 0x20004300, 0x20004400, 0x20004500,
)
LCD_VT = 0x91516A40
LCD_ACK, STORAGE_REPLY = 0x10062A01, 0x10061603
SITI_HEADER, MANAGER_EVENT, APP_EVENT = 0x20061A00, 0x20307, 0x2010C
APP_MANAGER, APP_STATE, APP_CONTEXT, APP_HANDLE, DISPATCH, WRAPPER = (
    0x20005000, 0x20005400, 0x20005600, 0x20005800, 0x20005900, 0x20005A00,
)
APP_STATE_VT, SYSC_APP_VT = 0x9151EB44, 0x9151CFA8
UIFM_VT, UIFA_VT = 0x91532900, 0x9151D354
COPY = ((0x90274B08, 0x90274B6C), (0x90274BBC, 0x90274C44))
GET_PTR, GET_COUNT = 0x90100744, 0x90100748  # Two stock leaf loads modelling a list owner.


def words(*values):
    return struct.pack(f"<{len(values)}I", *values)


def word(cpu, addr):
    return struct.unpack("<I", cpu.mem_read(addr, 4))[0]


def fields(size, *values):
    buf = bytearray(size)
    for offset, value in values:
        struct.pack_into("<I", buf, offset, value)
    return bytes(buf)


class Slice:
    """Stock executable spans only; host data patches are restricted to fixture RAM."""

    def __init__(self, data, windows, constants=()):
        self.windows = windows
        self.mem = make(data, windows, constants)
        self.regs = [0]*15
        self.regs[13:] = SP, RET | 1
        self.trace = []

    def step(self, entry, stop, *, limit=500):
        cpu, a, trace = run_cpu(self.mem, self.regs, entry, stop, self.windows, limit=limit)
        self.trace.extend(trace)
        for area in self.mem.regions:
            if "w" in area.mode:
                area.data[:] = cpu.mem_read(area.base, len(area.data))
        self.regs[:13] = [cpu.reg_read(getattr(a, f"UC_ARM_REG_R{i}")) for i in range(13)]
        self.regs[13:] = cpu.reg_read(a.UC_ARM_REG_SP), cpu.reg_read(a.UC_ARM_REG_LR)
        return cpu


def static(data):
    for pc, pool, expected in (
        (0x90032E08, 0x90033114, EVENT_PACKET),
        (0x90032E88, 0x9003311C, STORAGE_REPLY),
        (0x9004E16E, 0x9004E460, STORAGE_REPLY),
        (0x9004E546, 0x9004E898, STORAGE_REPLY-1),
        (0x9015A49A, 0x9015A4BC, 0x60000016),
        (0x90267784, 0x90267A0C, LCD_ACK),
    ):
        adjust_offset(data, pc, pool, expected)
    for address, expected in (
        (0x9145EC54, SITI_HEADER), (0x9145EC5C, 0x90320845),
        (0x9145E000, 0x42), (0x9145E008, 3), (0x9145E010, 0x43), (0x9145E018, 3),
        (0x9145D8F0, 0x10C), (0x9145D8FC, 0x110), (0x916AF3C8, 0x18), (0x916AF3CC, 1),
    ):
        assert_equal(u32(data, address), expected, f"source route at {h(address)}")
    return {
        "controller": rtti(data, CTRL_VT, "CSTBLController",
                           {0x64: 0x90032CA4, 0x6C: INBOUND, 0x78: 0x90029E90}),
        "view": rtti(data, INFO_VT, "CSTBLInfoView",
                     {0x10: 0x9025A85E, 0x14: 0x901FB3D6, 0xCC: 0x901FC666, 0xD0: 0x901FC672}),
        "mode9": thumb_jump(data, 0x901FB412, 0x902676E4),
        "mode9_post_control": thumb_jump(data, 0x902677C8, 0x90267640),
        "storage_class": rtti(data, 0x9152754C, "CSTMAProductService",
                              {0x14: 0x9004CA84, 0x1A0: 0x9004E82A}),
        "storage_type3_producer": thumb_jump(data, 0x9004CAC0, 0x9015AA64),
        "storage_type3_case": tbb(data, 0x9004E3EA, 3, 0x9004E4E4),
        "storage_drain_type3_case": tbb(data, 0x9004E13A, 3, 0x9004E15C),
        "storage_two_reply_sites": [thumb_jump(data, site, 0x9015A474)
                                    for site in (0x9004E170, 0x9004E552)],
        "reinitialize": thumb_jump(data, 0x90032E94, 0x90032CE2),
        "direct_event": thumb_jump(data, 0x90032E34, 0x90032AFA),
        "event_71": tbb(data, 0x9025A86A, EVENT, 0x9025A984),
        "app_manager": rtti(data, SYSC_APP_VT, "CSYSCAppManager", {8: 0x90321F18}),
        "app_run_state": rtti(data, APP_STATE_VT, "CSYSCAppRunState",
                              {0x10C: 0x903327C2, 0x110: 0x903327E4}),
        "app_initial_state": rtti(data, 0x9152AFEC, "CSYSCAppInitialState",
                                  {0x10C: 0x903327C2, 0x110: 0x903327E4}),
        "manager_send": rtti(data, UIFM_VT, "CUIFMJAppManagerHandle", {0x20: 0x90024DC2}),
        "manager_route": rtti(data, 0x9151F0CC, "CUIFMJAppManager", {0x18: 0x9002452E}),
        "app_send": rtti(data, UIFA_VT, "CUIFAJAppHandle", {0x30: 0x9002D7CE}),
        "app_dispatch_table": tbb(data, 0x9003FDAC, 11, 0x9003FE20),
        "app_dispatch_unpack": thumb_jump(data, 0x9003FE24, 0x900F49D8),
    }


def foreground(data, mode):
    """Enter after the common view initializer, not at reset or firmware entry."""
    windows = ((ENTRY, 0x901FB3F0), (0x901FB400, 0x901FB432),
               (0x90251A38, 0x90251A3C), (0x90267604, 0x9026760E), (0x90267622, 0x90267626),
               (0x90258292, 0x902582A6), (0x90274A7E, 0x90274A82), (0x90165FF0, 0x90165FF4))
    memory = Slice(data, windows, ((0x901FB3F0, 15), (MODEL_VT+0xC, 4),
                                   (0x902679F8, 8), (0x901663A8, 4)))
    memory.mem.map(VIEW, fields(0x1F4, (0, INFO_VT), (0x24, MODEL)), "r")
    memory.mem.map(MODEL, fields(0x84, (0, MODEL_VT), (0x80, mode)), "rw")
    memory.mem.map(0x1012580C, words(1), "r")  # Display configuration already initialized.
    memory.mem.map(SERVICE, words(VT), "r")
    memory.mem.map(VT, words(0, 0), "r")  # Stop before the external property setter.
    memory.regs[4] = VIEW
    memory.regs[13] -= 16
    memory.mem.write(memory.regs[13]+12, 4, RET|1, 0)
    if mode == 9:
        cpu = memory.step(ENTRY, 0x902676E4)
        assert_equal(memory.regs[:4], [DISPLAY_CONFIG, 0, 0, 1], "mode-9 LCD control call")
        assert_equal(word(cpu, memory.regs[13]), 1, "mode-9 stack argument")
        assert_equal(memory.regs[14], 0x901FB417, "display call return address")
        memory.regs[0] = OK  # LCD request/reply is a separate firmware transaction.
        cpu = memory.step(0x901FB416, 0x902582A4)
        assert_equal(memory.regs[:2], [SERVICE, 0x691], "mode-9 following property write")
        assert_equal(word(cpu, memory.regs[2]), 0, "mode-9 property value")
    else:
        cpu = memory.step(ENTRY, SETUP)
        assert_equal(memory.regs[0], VIEW, "ordinary setup receives original view")
    assert_equal(cpu.mem_read(MODEL+0x80, 1)[0], 0, "foreground consumes entry mode")
    return {"mode": mode, "mode_consumed": True, "instructions": len(memory.trace),
            "ordinary_setup": mode != 9, "lcd_control": mode == 9}


def lcd_roundtrip(data):
    """Mode-9 control messages; only port allocation and delivery are modeled."""
    send = ((0x902D43F4, 0x902D440E), (0x902D4368, 0x902D43BC), (0x902D43C2, 0x902D43F4))
    memory = Slice(data, send, ((0x902D4724, 16), (0x902D43BC, 6),))
    memory.mem.map(LCD_DEV, fields(0x20, (0, LCD_VT), (8, QUEUE)), "rw")
    memory.mem.map(QUEUE, words(VT), "r")
    memory.mem.map(VT, words(0, 0), "r")
    memory.mem.map(MSG, bytes(24), "rw")
    memory.regs[:3] = LCD_DEV, 1, PORT  # Same option the mode-9 helper chooses.
    memory.step(0x902D43F4, 0x902D4386)
    assert_equal(memory.regs[0], QUEUE, "mode-9 allocation from LCD task port")
    memory.mem.write(memory.regs[1], 4, MSG, 0)
    memory.regs[0] = OK
    cpu = memory.step(0x902D4388, 0x902D43E8)
    request = bytes(cpu.mem_read(MSG, 24))
    assert_equal(request, words(LCD_REQUEST, 0, PORT, PORT_KIND, 0, 0x100), "packed request")
    assert_equal((memory.regs[:2], word(cpu, LCD_DEV+12)), ([QUEUE, MSG], 0), "request transfers reply port")
    sent = len(memory.trace)

    receive = ((0x9028F318, 0x9028F328), (0x9028F948, 0x9028F9D0), (0x9028FA00, 0x9028FA08),
               (0x9028F554, 0x9028F57C), (0x9028F57C, 0x9028F596), (0x9028F5F2, 0x9028F606),
               (0x9028F3C4, 0x9028F43A), (0x902D4604, 0x902D4652), (0x902D45EE, 0x902D45F2), (0x902D4502, 0x902D4506))
    constants = ((0x9028F9D0, 6), (0x9028FA50, 4), (0x9028F6E8, 12), (LCD_VT+0x7C, 4))
    memory = Slice(data, receive, constants)
    memory.mem.map(LCD_TASK, fields(0x90, (0x14, DISPLAY_LIST)), "rw")
    memory.mem.map(DISPLAY_LIST, words(LCD_DEV, 0, 0, 0), "r")
    memory.mem.map(LCD_DEV, fields(0x20, (0, LCD_VT)), "r")  # No layers present yet.
    memory.mem.map(PORT, words(VT), "r")
    memory.mem.map(VT, words(0, 0), "r")
    memory.mem.map(MSG, request, "r")
    memory.mem.map(ACK_BUFFER, bytes(24), "rw")
    memory.regs[0] = LCD_TASK
    cpu = memory.step(0x9028F318, 0x9028F328)
    assert_equal(bytes(cpu.mem_read(LCD_TASK+32, 4)), bytes([1])*4, "stock LCD initialization tail")
    memory.regs[:2] = LCD_TASK, MSG
    memory.step(0x9028F948, 0x9028F3EA)
    assert_equal(memory.regs[0], PORT, "LCD ACK allocates through supplied caller port")
    memory.mem.write(memory.regs[1], 4, ACK_BUFFER, 0)
    memory.regs[0] = OK
    cpu = memory.step(0x9028F3EC, 0x9028F430)
    ack = bytes(cpu.mem_read(ACK_BUFFER, 24))
    assert_equal(ack, words(LCD_ACK, 0, 0, PORT_KIND, OK, 0), "native LCD ACK")
    assert_equal(memory.regs[:2], [PORT, ACK_BUFFER], "stock post returns ACK on caller port")
    received = len(memory.trace)

    # The waiting mode-9 helper reads exactly this native record from its
    # caller port. We stop at the free-record path before further device work.
    waits = ((0x90267778, 0x90267790),)
    memory = Slice(data, waits, ((0x90267A0C, 4),))
    memory.mem.map(MSG, ack, "r")
    memory.mem.write(SP+0x18, 4, MSG, 0)
    memory.regs[0] = memory.regs[6] = OK
    memory.step(0x90267778, 0x90267790)
    assert_equal((memory.regs[0], 0x9026778A in memory.trace), (OK, True), "matching control ACK")
    return ack, {"request_id": h(LCD_REQUEST), "reply_id": h(LCD_ACK), "request_steps": sent,
                 "reply_steps": received, "waiter_steps": len(memory.trace),
                 "reply_port": "same caller port, not a CSTBL refresh record"}


def wrap_storage_reply(data, status, *, drain=False):
    """Use native record packer after the type-3 command result is prepared."""
    if drain:
        entry, resume = 0x9004E15C, 0x9004E174
        windows = ((entry, resume), (0x9015A474, 0x9015A4B8))
        constants = ((0x9004E460, 4), (0x9015A4BC, 4))
    else:
        entry, resume = 0x9004E53C, 0x9004E556
        windows = ((entry, resume), (0x9015A474, 0x9015A4B8))
        constants = ((0x9004E898, 4), (0x9015A4BC, 4))
    memory = Slice(data, windows, constants)
    memory.mem.map(MSG, bytes(24), "rw")
    memory.mem.map(PORT, words(VT), "r")
    memory.mem.map(VT, words(0, 0), "r")
    memory.mem.map(NESTED, bytes([2]), "r")  # Arbitrary valid-size device selector.
    if drain:
        memory.regs[0:2] = PORT, NESTED
        memory.regs[9:12] = CTRL, status, 0
    else:
        memory.regs[4:7] = NESTED, PORT, status
        memory.mem.write(SP+0x2C, 4, CTRL, 0)
    memory.step(entry, 0x9015A48C)
    assert_equal(memory.regs[0], PORT, "response is packed for caller-provided reply port")
    memory.mem.write(memory.regs[1], 4, MSG, 0)
    memory.regs[0] = OK  # Model successful allocation, not task delivery.
    cpu = memory.step(0x9015A48E, 0x9015A4B4)
    assert_equal(memory.regs[:2], [PORT, MSG], "stock post receives packed response")
    result = bytes(cpu.mem_read(MSG, 24))
    assert_equal(result, words(STORAGE_REPLY, 0, 0, 0x60000016, status, 2), "native storage reply structure")
    return result, len(memory.trace)


def source_event(data, value):
    """Feed the stock SYSC converter a type-8 state byte; not a physical input trace."""
    windows = ((0x903207B8, 0x903207DE), (0x90320844, 0x90320898),
               (0x9024132C, 0x90241346), (0x90323B10, 0x90323B3C), (0x90323B4C, 0x90323B6C), *COPY[:1])
    constants = ((0x90320B24, 4), (0x90320B44, 4), (0x90323D10, 4),
                 (0x90323B3C, 16), (0x9145F918, 28), (0x9145E8F4, 1024),
                 (0x9145EEF4, 0x9145F2AC-0x9145EEF4))
    memory = Slice(data, windows, constants)
    memory.mem.map(MSG, words(SITI_HEADER, 8, 0, 0x6000001A)+bytes([value, 0, 0, 0])+bytes(12), "r")
    memory.regs[0] = MSG
    memory.step(0x903207B8, RET, limit=1400)
    return memory.regs[0], len(memory.trace)


def app_state_event(data, event, flag, mode=0):
    """Run the current-state dispatch up to any actual outbound GUI notification."""
    windows = ((0x90321F18, 0x90321F64), (0x903327C2, 0x903327FC))
    constants = ((0x90321FEC, 4), (0x9145D700, 104*12), (APP_STATE_VT+0x10C, 8),
                 (SYSC_APP_VT+8, 4))
    memory = Slice(data, windows, constants)
    memory.mem.map(APP_MANAGER, fields(0x27C, (0, SYSC_APP_VT), (0x278, APP_STATE)), "r")
    memory.mem.map(APP_STATE, fields(0x14, (0, APP_STATE_VT), (0x10, APP_CONTEXT)), "r")
    memory.mem.map(APP_CONTEXT, fields(0x140, (0x68, mode), (0x13C, flag)), "rw")
    memory.regs[:2] = APP_MANAGER, event
    wanted = {0x42: 0x46, 0x43: 0x47}.get(event)
    emits = event == 0x42 and mode not in (2, 3) or event == 0x43 and flag != 0
    cpu = memory.step(0x90321F18, 0x9024150A if emits else RET, limit=1200)
    if emits:
        assert_equal(memory.regs[0], wanted, "native event notification")
        if event == 0x42:
            memory.regs[0] = OK  # Successful submission; downstream handler checked separately.
            cpu = memory.step(0x903327DA, RET)
    remaining = word(cpu, APP_CONTEXT+0x13C)
    assert_equal(remaining, (1 if event == 0x42 else 0) if emits else flag, "paired app-state flag")
    return {"event": event, "mode": mode, "flag_before": flag, "flag_after": remaining,
            "notification": wanted if emits else None, "instructions": len(memory.trace)}


def ui_send(data, event, *, to_app=False):
    """Pack stock two-word UI payload and transport header; mock port allocation."""
    first = (0x9002D7CE, 0x9002D7D2) if to_app else (0x90024DC2, 0x90024DC6)
    code = (0x9002D78A, 0x9002D7CE) if to_app else (0x90024D7E, 0x90024DC2)
    constants = ((0x9002D7DC, 12),) if to_app else ((0x90024EB8, 16),)
    windows = (first, code, (0x9003FA20, 0x9003FA80), (0x9003FA8A, 0x9003FABC),
               (0x9003FB16, 0x9003FB68), (0x9003FCD8, 0x9003FCE8), (0x9003F62C, 0x9003F644),
               (0x9003F658, 0x9003F666), (0x9003F6FE, 0x9003F726), (0x90274A82, 0x90274AB0),
               (0x90274B70, 0x90274BBA), *COPY, (0x90031938, 0x90031972), (0x90034EC0, 0x90034ED8),
               (0x9003F810, 0x9003F818))
    constants += ((0x9003FBAC, 28), (0x9003FD44, 4), (0x9003FA08, 4))
    memory = Slice(data, windows, constants)
    memory.mem.map(APP_HANDLE, fields(0x38, (0x30, PORT), (0x34, PORT)), "r")
    memory.mem.map(PORT, words(VT), "r")
    memory.mem.map(VT, words(0, 0), "r")
    memory.mem.map(MSG, bytes(32), "rw")
    memory.regs[:3] = APP_HANDLE+0x2C, event, 0
    memory.step(first[0], 0x9003194E)
    assert_equal(memory.regs[0], PORT, "allocation on configured UI port")
    memory.mem.write(memory.regs[1], 4, MSG, 0)
    memory.regs[0] = OK
    cpu = memory.step(0x90031950, 0x90031968)
    assert_equal(memory.regs[:2], [PORT, MSG], "stock post receives packed UI command")
    packet = bytes(cpu.mem_read(MSG, 32))
    assert_equal(struct.unpack_from("<I", packet)[0], APP_EVENT if to_app else MANAGER_EVENT, "UI header")
    assert_equal(struct.unpack_from("<II", packet, 16), (event, 0), "UI event and argument")
    return packet, len(memory.trace)


def manager_relay(data, payload):
    """Unpack the manager's actual payload and select the active STBL handle."""
    windows = ((0x90024506, 0x90024522), (0x9002ECF4, 0x9002ED00),
               (0x9003F8C2, 0x9003F8F2), (0x9003F658, 0x9003F666), *COPY)
    constants = ((0x9002ED00, 4), (UIFA_VT+0x30, 4))
    memory = Slice(data, windows, constants)
    memory.mem.map(MSG, bytes(0x1D)+payload[16:32], "r")
    memory.mem.map(APP_HANDLE+0x2C, words(UIFA_VT), "r")
    memory.regs[4:6] = APP_HANDLE+0x2C, MSG
    memory.step(0x90024506, 0x9002D7CE)
    assert_equal(memory.regs[:3], [APP_HANDLE+0x2C, EVENT, 0], "active app gets unpacked event 71")
    return memory.regs[1], len(memory.trace)

def incoming(data, payload, *, visible=True, ready=True, event=None, app_event=False):
    """Dispatch an already-delivered record; no scheduler or event order claimed."""
    windows = (
        (0x90032DFA, 0x90032E36), (0x90032E7A, 0x90032EBE),
        (0x90032CE2, 0x90032CFC), (0x90032AFA, 0x90032B1C), (0x90031D2A, 0x90031D30),
        (0x9003FF50, 0x9003FF82), (0x9011B838, 0x9011B85A), (0x9011B860, 0x9011B868),
        (GET_PTR, GET_COUNT+4), (0x900F0384, 0x900F0390),
        (0x9025ACD4, 0x9025ACE0), (0x901FC666, 0x901FC682), (0x901FC6A4, 0x901FC6B8),
        (0x902585BA, 0x902585D2), (0x90274A7E, 0x90274A82), (0x90165FF0, 0x90165FF4),
        (0x9025A85E, 0x9025A86E), (0x9025A984, 0x9025A998), (0x9025A952, 0x9025A954),
        (0x9025AA2E, 0x9025AA30), (0x9025A6C0, 0x9025A6D4),
        (0x90029E90, 0x90029ED2), (0x90029F16, 0x90029F18), (0x9002A0FE, 0x9002A104),
        (0x9003FD72, 0x9003FDB0), (0x9003FE20, 0x9003FE2A), (0x9003FE38, 0x9003FE46),
        (0x900F49D8, 0x900F4A04), (0x900F498C, 0x900F49D8),
        (0x90032CA4, 0x90032CC6), (0x9003F8C2, 0x9003F8F2), (0x9003F658, 0x9003F66C),
        (0x9003FA0C, 0x9003FA20), (0x9003FCD8, 0x9003FD2C), (0x9003FD2C, 0x9003FD32),
        (0x9003FB68, 0x9003FB7E), (0x9003F644, 0x9003F64A),
        (0x900F00E2, 0x900F018E), (0x9003F62C, 0x9003F644), (0x90274A82, 0x90274AB0),
        (0x90274B70, 0x90274BBA), *COPY,
    )
    constants = ((0x90033110, 16), (0x9011B85C, 4), (0x90032C08, 4), (0x901663A8, 4),
                 (INFO_VT, 0xD4), (CTRL_VT, 0x7C), (0x9025A86E, 100), (0x90029F20, 24),
                 (0x9003FDB0, 12), (0x9003FE50, 12), (0x900F4A30, 4), (0x9003FBAC, 4),
                 (0x9003FD44, 4), (0x9003FA08, 4))
    memory = Slice(data, windows, constants)
    memory.mem.map(CTRL, fields(0x90, (0, CTRL_VT), (0x18, LIST), (0x20, 0xFFFFFFFF)), "rw")
    memory.mem.map(LIST, fields(0x40, (0x3C, LIST+0x40)), "r")
    memory.mem.map(LIST+0x40, fields(0x18, (0, VT), (0x10, NODE if ready else 0), (0x14, int(ready))), "r")
    memory.mem.map(VT, fields(0x28, (0, GET_PTR|1), (0x1C, GET_PTR|1), (0x24, GET_COUNT|1)), "r")
    memory.mem.map(NODE, fields(0x14, (0, VT), (0x10, RECORD)), "r")
    memory.mem.map(RECORD, fields(12, (8, VIEW)), "r")
    memory.mem.map(VIEW, fields(0x1F4, (0, INFO_VT), (0x14, 17), (0x24, MODEL)), "rw")
    memory.mem.map(SERVICE, words(VT), "r")
    memory.mem.map(MSG, payload, "r")
    if event is not None:
        memory.mem.map(NESTED, fields(0x2C, (0x24, event)), "r")
    if app_event:
        memory.mem.map(WRAPPER, fields(12, (8, CTRL)), "r")
    memory.regs[:2] = WRAPPER if app_event else CTRL, MSG

    header = struct.unpack_from("<I", payload)[0]
    if app_event:
        cpu = memory.step(0x9003FD72, SETUP if ready else RET)
        ordinary, route = ready, "app-event-71" if ready else "no-ordinary-setup"
        assert_equal(0x900F49D8 in memory.trace, True, "app dispatcher uses native event unpacker")
        if ready:
            assert_equal(memory.regs[0], VIEW, "app event 71 selects ordinary INFO setup")
        else:
            assert_equal(word(cpu, VIEW+0x14), 17, "missing view leaves INFO alone")
    elif ready and header == STORAGE_REPLY:
        memory.step(INBOUND, 0x902585CC)
        assert_equal(memory.regs[:3], [SERVICE, 0x2D4, 4], "gated reinitialize reads backed property")
        memory.mem.write(memory.regs[3], 4, int(visible), 0)
        memory.regs[0] = OK  # Model the Info property read, not the setup.
        cpu = memory.step(0x902585CE, SETUP if visible else 0x901F9E9C)
        assert_equal(word(cpu, VIEW+0x14), 0, "native reinitialize clears view state")
        assert_equal(memory.regs[0], VIEW, "selected INFO view")
        ordinary, route = visible, "storage-reinitialize"
    elif ready and event == EVENT:
        memory.step(INBOUND, SETUP)
        assert_equal(memory.regs[0], VIEW, "event 71 selects ordinary INFO setup")
        ordinary, route = True, "typed-event-71"
    else:
        cpu = memory.step(INBOUND, RET)
        assert_equal(word(cpu, VIEW+0x14), 17, "non-matching path leaves view state alone")
        ordinary, route = False, "no-ordinary-setup"
    assert_equal(0x901FC666 in memory.trace, ready and (event == EVENT or app_event), "event 71 dispatch only")
    assert_equal(0x9025ACD4 in memory.trace, ready and header == STORAGE_REPLY, "typed reinitialize only")
    return {"message_id": h(header), "active_view": ready, "ordinary_setup": ordinary,
            "instructions": len(memory.trace), "route": route}


def timer(trace):
    model = StartupOverlay("DEVO / D3VO.RU")
    model.begin_boot(1, 0)
    model.observe("mode-9", 1, 10)
    assert_equal(model.text_at(1, 10), None, "control request never starts the timer")
    # The stock dispatcher reached setup; it did NOT prove a successful caption
    # or actual visibility. Keep the two distinct in every clock sample.
    model.observe("ordinary-info-output", 1, 80, accepted=False)
    assert_equal(model.text_at(1, 80), None, "dispatcher alone never starts the timer")
    model.observe("ordinary-info-output", 1, 125, accepted=True)
    model.observe("ordinary-info-output", 1, 300, accepted=True)
    samples = [(t, model.text_at(1, t)) for t in (300, 1124, 1125, 1200)]
    assert_equal([x[1] for x in samples], ["DEVO / D3VO.RU", "DEVO / D3VO.RU", None, None],
                 "first accepted caption starts one unextended window")
    return {"ordinary_route": trace["route"], "clock": "synthetic host milliseconds",
            "acceptance": "synthetic, separate from native setup", "samples": samples}


def verify(data):
    exact_image(data)
    evidence = static(data)
    reply, packed_steps = wrap_storage_reply(data, OK)
    error_reply, drain_steps = wrap_storage_reply(data, 0xF0000008, drain=True)
    ack, lcd = lcd_roundtrip(data)
    on, on_steps = source_event(data, 1)
    off, off_steps = source_event(data, 2)
    other, other_steps = source_event(data, 0)
    assert_equal((on, off, other), (0x42, 0x43, 0), "type-8 state bytes decode to paired events")
    enter = app_state_event(data, on, 0)
    leave = app_state_event(data, off, enter["flag_after"])
    duplicate = app_state_event(data, off, leave["flag_after"])
    blocked = app_state_event(data, on, 0, mode=2)
    early = app_state_event(data, off, blocked["flag_after"], mode=2)
    packet, manager_steps = ui_send(data, leave["notification"])
    code, relay_steps = manager_relay(data, packet)
    app_packet, app_steps = ui_send(data, code, to_app=True)
    cases = {
        "app_event_71": incoming(data, app_packet, app_event=True),
        "app_event_71_without_view": incoming(data, app_packet, app_event=True, ready=False),
        "lcd_ack": incoming(data, ack),
        "storage_reply_with_view": incoming(data, reply),
        "storage_reply_without_view": incoming(data, reply, ready=False),
        "storage_reply_display_gate_off": incoming(data, reply, visible=False),
        "storage_error_reply_with_view": incoming(data, error_reply),
        "typed_event_71": incoming(data, words(EVENT_PACKET, 0, 0, 0, 1, NESTED), event=EVENT),
    }
    return {
        "static": evidence,
        "mode9": foreground(data, 9),
        "lcd_roundtrip": lcd,
        "mode0_first_entry_control": foreground(data, 0),
        "storage_packer_steps": {"direct": packed_steps, "drain": drain_steps},
        "incoming": cases,
        "event_71_source": {
            "input_id": h(SITI_HEADER), "input_type": 8, "input_steps": [on_steps, off_steps, other_steps],
            "events": {"enter": enter, "leave": leave, "duplicate_leave": duplicate,
                       "blocked_enter": blocked, "leave_without_enter": early},
            "ui_route": {"manager_id": h(MANAGER_EVENT), "app_id": h(APP_EVENT),
                         "manager_pack_steps": manager_steps, "manager_relay_steps": relay_steps,
                         "app_pack_steps": app_steps},
        },
        "host_policy": timer(cases["app_event_71"]),
        "limits": ["Host supplied active view, list entries, display-initialized marker, property and port results.",
                   "The probe stops at ordinary setup entry or its alternative; it does not boot firmware or show pixels.",
                   "The source of the separate typed packet is not proved; stock event 71 also has a verified app-state relay.",
                   "The physical producer of SITI subtype 8, scheduler deliveries and first visible LCD frame are not proven."],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("firmware", type=Path)
    args = parser.parse_args()
    try:
        with args.firmware.open("rb") as stream:
            report = verify(stream.read(SIZE+1))
        print(json.dumps(report, indent=2))
    except (OSError, ValueError, ProbeFault) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
