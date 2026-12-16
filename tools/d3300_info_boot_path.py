#!/usr/bin/env python3
"""Check the static C1.02 B boot/INFO seam. Does not execute firmware."""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
from pathlib import Path

from d3300_info_table_evidence import BASE, SHA256, SIZE, adjust_offset, assert_equal, h, read, u32


def signed(value: int, width: int) -> int:
    return value - (1 << width) if value & (1 << (width - 1)) else value


def thumb_branch(data: bytes, site: int) -> int:
    """Decode the unconditional Thumb B, B.W and BL forms used by this trace."""
    a = int.from_bytes(read(data, site, 2), "little")
    if a & 0xF800 == 0xE000:
        return site + 4 + signed((a & 0x7FF) << 1, 12)
    if a & 0xF800 == 0xF000:
        b = int.from_bytes(read(data, site + 2, 2), "little")
        if b & 0xD000 in (0x9000, 0xD000):
            s = (a >> 10) & 1
            i1 = 1 ^ (((b >> 13) & 1) ^ s)
            i2 = 1 ^ (((b >> 11) & 1) ^ s)
            delta = s << 24 | i1 << 23 | i2 << 22 | (a & 0x3FF) << 12 | (b & 0x7FF) << 1
            return site + 4 + signed(delta, 25)
    raise ValueError(f"not an unconditional immediate Thumb branch at {h(site)}")


def tbb(data: bytes, site: int, index: int) -> int:
    if index < 0:
        raise ValueError("negative table index")
    a, b = struct.unpack("<HH", read(data, site, 4))
    if a != 0xE8DF or b & 0xFFF0 != 0xF000:
        raise ValueError(f"not a PC-based byte jump table at {h(site)}")
    table = site + 4
    return table + 2 * read(data, table + index, 1)[0]


def loc(address: int) -> dict:
    return {"rom": h(address), "file_offset": h(address - BASE)}


def words(data: bytes, site: int, expected: tuple[int, ...], meaning: str) -> dict:
    got = struct.unpack("<" + "I" * len(expected), read(data, site, 4 * len(expected)))
    assert_equal(got, expected, meaning)
    return {**loc(site), "words": list(map(h, got)), "observed": meaning}


def rtti(data: bytes, table: int, label: str, slots: dict[int, int]) -> dict:
    typeinfo = u32(data, table - 4)
    name = u32(data, typeinfo + 4)
    rawn = f"{len(label)}{label}".encode() + b"\0"
    assert_equal(read(data, name, len(rawn)), rawn, label)
    return {"class": label, "vtable": loc(table), "rtti": loc(typeinfo), "name": loc(name),
            "slots": [words(data, table + off, (target | 1,), f"{label} +{off:#x}")
                      for off, target in slots.items()]}


def verify(data: bytes) -> dict:
    if len(data) != SIZE or hashlib.sha256(data).hexdigest() != SHA256:
        raise ValueError("expected exact stock D3300 C1.02 decoded B component")
    calls = (
        (0x90020C3E, 0x900207C4, "construct CJFBSTask"),
        (0x900208F8, 0x9002084A, "task startup supplies all nine initialization stages"),
        (0x90020878, 0x90020E28, "resolve indexed plugin"),
        (0x90020F3A, 0x90021200, "install service vtable in the same subobject"),
        (0x90020F7A, 0x90021150, "install send plugin in its separate subobject"),
        (0x900208C6, 0x900207F8, "notify only on reaching end of the nine-stage sweep"),
        (0x90020828, 0x90020E5A, "get CJFBSSendMessagePlugin object"),
        (0x90021160, 0x90022722, "fetch CSYSCControlMain"),
        (0x90022702, 0x90024ED4, "construct CSYSCControlMain"),
        (0x903208C6, 0x9024146C, "event converter obtains subtype from the message"),
        (0x9024146C, 0x90323A80, "extract byte at packed message +16"),
        (0x90241676, 0x90320B7E, "routing lookup resolves system object"),
        (0x90320BB2, 0x90325FA8, "construct SysManager as object 1"),
        (0x90320BCE, 0x90321BE4, "construct AppManager as object 3"),
        (0x90325FBE, 0x9032BF5E, "construct SysBootUpPreInitState"),
        (0x90325FC8, 0x9032C22C, "construct SysBootUpReleaseState"),
        (0x90325FD2, 0x9032C3BC, "construct SysRunState"),
        (0x9032C0C6, 0x9032C0A2, "test the six PreInit readiness fields"),
        (0x9032C0D4, 0x9032C03C, "all-ready path"),
        (0x9032C09E, 0x90326168, "switch to BootUpRelease"),
        (0x9032C27A, 0x902414F2, "register UI notification port"),
        (0x902414F2, 0x90324770, "notification registration, not STBL activation"),
        (0x9032C288, 0x90326168, "switch to Run"),
        (0x9032C522, 0x902415A0, "get Obj3 (AppManager)"),
        (0x902415A2, 0x90320B7E, "object lookup with r0=3"),
        (0x90321C1E, 0x90327A48, "construct AppInitialState"),
        (0x90327B2C, 0x9032D384, "permitted Initial branch generates STBL startup"),
        (0x9032D38E, 0x90274B6C, "zero 20-byte parameter area"),
        (0x9032D3A2, 0x902414FE, "target=2, previous=0"),
        (0x902414FE, 0x903248B4, "resolve typed app request"),
        (0x903248D2, 0x90324898, "resolve STBL's app type"),
        (0x903248EC, 0x90324874, "construct the typed payload"),
        (0x903248FA, 0x9032481E, "send app request only when the payload exists"),
        (0x90324640, 0x900F03E6, "carry startup mode byte into activation parameter"),
        (0x90324648, 0x900F03F8, "store zero at activation parameter +16"),
        (0x9002310E, 0x90028ED8, "construct STBL controller"),
        (0x9003FDC0, 0x900F466C, "app activation dispatch"),
        (0x9003FDDE, 0x900F4756, "app foreground dispatch"),
        (0x900333E6, 0x901F9E10, "allocate CSTBLInfoView"),
        (0x901F9E3A, 0x901F9CEC, "construct allocated INFO view"),
        (0x90029072, 0x90031B90, "activate/attach selected view"),
        (0x900290AC, 0x900328F0, "enter foreground with flag 0"),
        (0x900328FC, 0x90031E60, "invoke first view"),
        (0x90031E62, 0x90031E48, "load first view, if present"),
        (0x901FB412, 0x902676E4, "mode 9 uses distinct control path"),
        (0x902676FC, 0x90267626, "select display device for mode-9 control"),
        (0x9026763C, 0x9012EB08, "default device selector 0"),
        (0x9012EB0C, 0x900F4538, "get display device registry"),
        (0x9012EB16, 0x900F4640, "read the indexed device pointer"),
        (0x900F45FE, 0x9016701C, "populate registry"),
        (0x9016701E, 0x9029AD3C, "construct/get LCD controller for index 0"),
        (0x9029AD50, 0x9029ACFC, "initialize CDPCNLCDCtrl"),
        (0x902D4402, 0x902D4368, "LCD controller prepares mode-9 control command"),
        (0x900F4620, 0x9028F356, "register same device array with display task"),
        (0x9028FA04, 0x9028F554, "route LCD command after service 0x6000002A dispatch"),
        (0x9028F5F6, 0x9028F3C4, "acknowledge LCD command via its supplied reply port"),
        (0x901FB41E, 0x90258292, "mode 9 ends in context property setter"),
        (0x901FB430, 0x901FAE80, "ordinary INFO setup reached by mode 0/1/8"),
        (0x901FC668, 0x901FAE80, "view callback +0xCC also reaches setup"),
        (0x90032E94, 0x90032CE2, "alternate message 0x10061603 path"),
        (0x90032CF2, 0x9025ACD4, "active view reinitialize"),
        (0x901FC6A6, 0x901FAE80, "view callback +0xD0 may repeat setup"),
        (0x9004E170, 0x9015A474, "separate command reply can emit 0x10061603"),
        (0x901FB05E, 0x901FA782, "ordinary INFO setup runs predicate selector"),
        (0x901FB220, 0x901FAB78, "selected row checked before caption submission"),
        (0x901FABD8, 0x901FA574, "low 16 bits of resource word submitted"),
        (0x901FB23C, 0x901FA574, "alternate fixed-resource path"),
        (0x901FA624, 0x90263C4A, "preserve selected resource ID in text payload"),
    )
    direct = []
    for pc, expected, meaning in calls:
        got = thumb_branch(data, pc)
        assert_equal(got, expected, meaning)
        direct.append({**loc(pc), "target": loc(got), "observed": meaning})

    branches = []
    for pc, idx, target in ((0x90020E2E, 2, 0x90020E42),
                            (0x900211AA, 0, 0x900211B6),
                            (0x900230F0, 0, 0x900230FC), (0x900333C6, 0, 0x900333E4),
                            (0x901FB3EC, 0, 0x901FB42A), (0x901FB3EC, 1, 0x901FB42A),
                            (0x901FB3EC, 8, 0x901FB42A), (0x901FB3EC, 9, 0x901FB400),
                            (0x902D43B8, 5, 0x902D43D0), (0x9028F9CC, 5, 0x9028FA00),
                            (0x9025A86A, 71, 0x9025A984), (0x9004E13A, 3, 0x9004E15C)):
        assert_equal(tbb(data, pc, idx), target, f"TBB {h(pc)}[{idx}]")
        branches.append({**loc(pc), "index": idx, "table_byte": loc(pc + 4 + idx), "target": loc(target)})

    literals = []
    for pc, pool, value in ((0x90020C3A, 0x90020C50, 0x102F2978),
                            (0x900207CC, 0x90020BCC, 0x9154B0DC),
                            (0x90020856, 0x90020BD4, 0x909151A0),
                            (0x90020E42, 0x90020F8C, 0x1011D578),
                            (0x90020E5A, 0x90020F8C, 0x1011D578),
                            (0x90021200, 0x90021358, 0x91521B00),
                            (0x90021150, 0x900211F0, 0x9152F7E4),
                            (0x90021198, 0x900211F8, 0x20030003),
                            (0x90022722, 0x90022744, 0x1011E100),
                            (0x90022714, 0x90022748, 0x102FD540),
                            (0x90024EDC, 0x90024FE0, 0x9151ED2C),
                            (0x903208CA, 0x90320B48, 0x9145F2AC),
                            (0x90320B86, 0x90320C0C, 0x9144B970),
                            (0x90320BAE, 0x90320C28, 0x103DBBE4),
                            (0x90320BCC, 0x90320C40, 0x103DBFD8),
                            (0x90325FB0, 0x903262C0, 0x9151D23C),
                            (0x9032BF6C, 0x9032C220, 0x91540264), (0x9032C236, 0x9032C290, 0x915402C8),
                            (0x9032C3C6, 0x9032C710, 0x9151EEC4), (0x90327A52, 0x90327C20, 0x9152AFEC),
                            (0x901F9CFA, 0x901FA148, 0x91519194),
                            (0x90326102, 0x903262C4, 0x9145FD6C), (0x903207DE, 0x90320B28, 0x9145DBE0),
                            (0x903207BA, 0x90320B24, 0x9145E8F4),
                            (0x903248A8, 0x903249DC, 0x9145F934),
                            (0x90028EE0, 0x900292DC, 0x9151CB48),
                            (0x90167022, 0x90167054, 0x103DCAC0),
                            (0x900F4602, 0x900F4658, 0x103DCAC0),
                            (0x9029AD04, 0x9029B0B8, 0x91516A40),
                            (0x9028F2E8, 0x9028F6D8, 0x9154ACC8),
                            (0x902D43FC, 0x902D4730, 0x20062A0C),
                            (0x902D439E, 0x902D4728, 0x6000002A),
                            (0x902D43A0, 0x902D472C, 0xDFF9D5F9),
                            (0x9028F9C4, 0x9028FA50, 0xDFF9D5F9),
                            (0x9028F55A, 0x9028F6EC, 0xEFF9D5FF),
                            (0x90267784, 0x90267A0C, 0x10062A01),
                            (0x90032E88, 0x9003311C, 0x10061603), (0x9004E16E, 0x9004E460, 0x10061603),
                            (0x901FAB98, 0x901FAF8C, 0x1010778C)):
        adjust_offset(data, pc, pool, value)
        literals.append({**loc(pc), "literal": loc(pool), "value": h(value)})

    fixed = (
        (0x9015B25C, "2068 c169 2046 8847", "task runner invokes startup slot +28"),
        (0x900208E0, "30b4 0021 0369 0122 02fa01f4 491c 2343 0929 0361 f8d3", "mark nine stages pending"),
        (0x9002086C, "05eb4508 59f82800 c1b2 5846", "use low byte of first word of each 12-byte stage"),
        (0x90020882, "d0f800c0 a268 4968 dcf80030 c9b2 9847", "dispatch mode from row +4 through service vtable slot 0"),
        (0x90020E42, "5248 1430 7047", "plugin 2 is the object at 0x1011D578+20"),
        (0x90020E5A, "4c48 1c30 7047", "send plugin is the object at 0x1011D578+28"),
        (0x900208BC, "6d1c 092d cfd3 0021 2046", "after the nine stages pass subtype 0"),
        (0x9002083A, "2068 2946 4268 2046 bde87040 1047", "call send plugin slot +4 with original subtype"),
        (0x9002119C, "c0e90024 c0e90243 1030", "message header then subtype destination at +16"),
        (0x900211B6, "0460 03e0", "send-plugin case 0 stores zero subtype"),
        (0x900211C2, "6868 0168 4a68 0099 9047", "send record on stored port through slot +4"),
        (0x90022716, "2060", "publish concrete CSYSCControlMain pointer to the getter's RAM cell"),
        (0x90024FAA, "c068 7047", "CSYSCControlMain +12 getter returns send interface"),
        (0x90323A80, "007c 7047", "read byte at message +16"),
        (0x9145F2AC, "0054 0155 0256", "subtype 0 maps to 0x54; adjacent subtypes differ"),
        (0x9024167A, "0168 8a68 3146 9047", "send logical event to chosen object's +8"),
        (0x90332C76, "7047", "PreInit ignores event 0x54 at slot +56; receiving state matters"),
        (0x90325FEC, "00f12401 c0f81811", "BootUpPreInit becomes current SysManager state"),
        (0x9032C0A2, "c26a 0021 52b1 426a 42b1 826a 32b1 026b 22b1 426b 12b1 806b 00b1 0121 0846 7047",
         "six PreInit flags must be nonzero"),
        (0x9032C09A, "00f16c01", "destination BootUpRelease at manager+108"),
        (0x9032617E, "c6f81841 2046 2168 8a68 2946 bde87040 1047", "commit new state and invoke +8"),
        (0x90326138, "d0f81801 cb07 00eb6100 01d0 0168 8a58 9047", "dispatch via current state vtable"),
        (0x9032C284, "00f19001", "destination Run at manager+144"),
        (0x902415A0, "0320", "select system object 3"),
        (0x9032C53A, "2868 c16a 2846 8847", "Run calls AppManager vtable +44; one of three call sites"),
        (0x90321C62, "00f14001 c0f87812", "AppInitialState becomes current"),
        (0x903220A6, "d4f87802 0168 0969 bde8f041 0847", "invoke current app state's +16"),
        (0x9032D38A, "1421 6846", "clear 20 bytes at request stack base"),
        (0x9032D392, "0120 0921 0022 8de80700 0021 0220 6a46", "write {1,9,0,0,0}; pass r0=2,r1=0,r2=stack"),
        (0x90324628, "2068 0121 0025 30b1 54f8040f 00b1 c1b2", "nonzero first word selects low byte of second"),
        (0x900F03E6, "09b1 0f29 01d3", "valid activation modes 1..14"),
        (0x900F03F0, "0173", "store activation mode at parameter +12"),
        (0x9003FDB0, "063d0b1015", "activation TBB indices 0 and foreground 4 reach distinct handlers"),
        (0x900F4692, "0268 926b 9047", "activation dispatch controller +56"),
        (0x900F4796, "0168 496c 8847", "foreground flag 0 dispatch controller +68"),
        (0x9002904E, "257b 0a2d 21d0", "activation mode 9 is not special mode 10"),
        (0x90029058, "80f88050", "copy activation mode into context +128"),
        (0x90031E50, "0028 04d0 0168 4969 bde81040 0847", "active view presence gate and vtable +20"),
        (0x901FB3E2, "10f8801f 0f29 0270 2fd2", "consume and clear one-shot mode at context +128"),
        (0x901FB408, "0121 0022 0b46 0091 1146", "mode 9 passes arguments 0,0,1,1 to display control"),
        (0x9026773C, "0246 3068 3946 0368 3046 9847", "dispatch LCD controller slot 0 with option and reply port"),
        (0x90167024, "2060", "the LCD controller becomes array element 0"),
        (0x900F4640, "4068 50f82100 7047", "device lookup reads registry's indexed pointer"),
        (0x902D43A6, "c0e90076 c0e90262 fa18 2379 062a 0375", "pack command, service word and device index"),
        (0x902D43D0, "e268 8260 e660 81f805b0", "pack original reply interface at +8 and control option at +21"),
        (0x9028F31A, "0122 4318 491c 0429 83f82020 f9db", "initialize device states to 1"),
        (0x9028F9A6, "a0f1c041 2a39 34d1", "task requires message service 0x6000002A"),
        (0x9028F568, "487d cbf1000b 0d7d 01f11007", "read the same option and packed LCD device index"),
        (0x9028F5FC, "8868 2b46 4a46 0090 f5e7", "existing state 1 replies success on request +8"),
        (0x9028F60E, "ca6c 0121 9047", "state 0 transition calls device +0x4C"),
        (0x9028F61C, "ca6d 0021 9047", "state 0 transition calls device +0x5C"),
        (0x90267780, "50f8101b a14a 9142 02d1 0068 b042 ded1", "compare LCD reply ID; test status when the ID matches"),
        (0x901FB37C, "04f8a00c", "ordinary view entry initializes view +124 to zero"),
        (0x9025A98C, "d0f8cc10 2046 bde87040 0847", "event 71 dispatch via view +204"),
        (0x9025ACD4, "0023 4361 0368 d3f8d030 1847", "reset view +20 and invoke +208"),
        (0x901FAB94, "05eb8501 fc48 00ebc106 317a 0129 0fd0 0429 0dd0", "84x40 INFO row access and type gate 1/4"),
        (0x901FABD2, "f068 81b2 2046", "load low16 of row +12"),
        (0x901FABDC, "94f87c00 2f28 05d1 1121 4ff47a72", "existing 1000ms action requires view +124 == 47"),
        (0x901FA672, "206b 0168 896d 8847 a063 b8b1", "create child via view implementation from +48"),
        (0x901FA686, "a06b 0168 01d0 ca6b 00e0 8a6b 6946 9047 b842 09d1",
         "prepare child with payload; compare return to 0xF0000000"),
    )
    instructions = []
    for pc, raw, meaning in fixed:
        expected = bytes.fromhex(raw)
        assert_equal(read(data, pc, len(expected)), expected, meaning)
        instructions.append({**loc(pc), "bytes": expected.hex(), "observed": meaning})

    return {
        "version": "Nikon D3300 B C1.02", "firmware_sha256": SHA256, "rom_base": h(BASE),
        "method": "Matches stock file identity, decodes direct branches, literal pools, indexed tables and C++ RTTI; never executes firmware.",
        "classes": [
            rtti(data, 0x9154B0DC, "CJFBSTask", {0x8: 0x9015B250, 0x1C: 0x900208E0}),
            rtti(data, 0x91521B00, "CJFBSServicePlugin", {0: 0x90021208}),
            rtti(data, 0x9152F7E4, "CJFBSSendMessagePlugin", {0: 0x9002115C, 4: 0x90021172}),
            rtti(data, 0x9151ED2C, "CSYSCControlMain", {0xC: 0x90024FAA}),
            rtti(data, 0x9151D23C, "CSYSCSysManager", {0x8: 0x90326102}),
            rtti(data, 0x91540264, "CSYSCSysBootUpPreInitState", {0x38: 0x90332C76}),
            rtti(data, 0x915402C8, "CSYSCSysBootUpReleaseState", {0x8: 0x9032C24E, 0x38: 0x9032C276}),
            rtti(data, 0x9151EEC4, "CSYSCSysRunState", {0x8: 0x9032C4BC}),
            rtti(data, 0x9151CFA8, "CSYSCAppManager", {0x2C: 0x90322068}),
            rtti(data, 0x9152AFEC, "CSYSCAppInitialState", {0x10: 0x90327A70}),
            rtti(data, 0x9151CB48, "CSTBLController", {0x38: 0x90029012, 0x44: 0x900290AC}),
            rtti(data, 0x91519194, "CSTBLInfoView", {0x14: 0x901FB3D6, 0xCC: 0x901FC666, 0xD0: 0x901FC672}),
            rtti(data, 0x91516A40, "CDPCNLCDCtrl", {0: 0x902D43F4, 0x4C: 0x9029B14C, 0x5C: 0x9029B1A6}),
            rtti(data, 0x9154ACC8, "CDPCNTask", {0x8: 0x9015B250, 0x10: 0x9028F948, 0x1C: 0x9028F35C}),
        ],
        "records": [
            words(data, 0x909151B8, (2, 2, 0), "initialization stage 2 invokes same service in mode 2, without copy"),
            words(data, 0x909151D0, (2, 1, 1), "initialization stage 4 invokes same service in mode 1, without copy"),
            words(data, 0x909151E8, (2, 0, 2), "initialization stage 6 invokes service in mode 0, covering INFO copy"),
            words(data, 0x9145EC94, (0x20030003, 0x91563D62, 0x903208C5, 0), "boot completion message converter"),
            words(data, 0x9145E120, (0x54, 0x91563D62, 1, 0x00070000), "event 0x54 route includes object 1"),
            words(data, 0x9145FDD8, (0x54, 0x38, 1), "event 0x54 invokes current SysManager state slot +56"),
            words(data, 0x9145F94C, (2, 0x40000002, 0x9032461D), "target 2 STBL activation parameter factory"),
            words(data, 0x9144B984, (0x1012B694,), "object 1 RAM pointer indirection"),
            words(data, 0x916B5614, (0x103DBC04,), "ROM copy data for object 1 pointer"),
            words(data, 0x9144B99C, (0x1012B6A0,), "object 3 RAM pointer indirection"),
            words(data, 0x916B5620, (0x103DBFD8,), "ROM copy data for object 3 pointer"),
        ],
        "direct_branches": direct, "byte_jump_tables": branches, "literal_references": literals, "instructions": instructions,
        "confidence": {
            "observed": ["CJFBSTask's initialization sweep can invoke mode 0 and emit subtype 0 of message 0x20030003; this maps to event 0x54.",
                         "BootUpRelease handles event 0x54; BootUpPreInit has a no-op for the same event, so delivery order matters.",
                         "Conditional boot-state paths lead to STBL activation with mode 9; INFO is selected for that activation.",
                         "CSTBLInfoView entry for mode 9 uses an LCD device control request/reply, not the ordinary INFO setup shown here.",
                         "Separate event 71 and 0x10061603 receiver paths, and mode 0/1/8, can reach ordinary INFO setup.",
                         "The ordinary selected-row caption path passes a resource ID to the child preparation layer and detects acceptance."],
            "inferred": ["A host overlay should start at first accepted ordinary INFO output in a given boot, not at power-on or view construction."],
            "unknown": ["Physical switch/reset-to-task scheduling and event timing on a device.",
                        "Which post-mode-9 event belongs to an actual physical power-on sequence.",
                        "Timing or identity of the first frame visible on the LCD.",
                        "Exact localized Lens not attached resource and whether it is first.",
                        "Any cross-CPU origin or transport; this ledger covers B only."],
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
