#!/usr/bin/env python3
"""D3300 B: recover the early PL330-shaped clear request, not a camera boot."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from d3300_info_table_evidence import SHA256, assert_equal, h, read, u32
from d3300_thumb_caption_probe import Memory, exact_image
from d3300_unicorn_caption_probe import run_cpu
from d3300_unicorn_info_gpu_source import registers
from d3300_unicorn_info_start_event import pack, word
from d3300_unicorn_info_resume import AP, seen
from d3300_unicorn_info_kr_record import peek
from d3300_unicorn_info_sysc import Bind, drive

LO, HI = 0x103DBBE4, 0x103DCAD0

BUF, DESC, CONTROL = 0xB801FC00, 0x9158A044, 0xA1610000
WINS = ((0x90353028, 0x9035302C), (0x903530BC, 0x903530C0),
        (0x90020098, 0x9002026C))


def setup_dma(data):
    mem = Memory()
    for lo, hi in WINS:
        mem.map(lo, read(data, lo, hi-lo), "rx")
    mem.map(DESC, read(data, DESC, 32), "r")
    mem.map(BUF, b"\xa5"*512, "rw")
    mem.map(0xB801FFC0, bytes(48), "rw")
    mem.map(0xA2000034, pack(0x80), "rw")
    mem.map(CONTROL+32, pack(0, 0, 0, 0), "rw")
    mem.map(CONTROL+0xD00, pack(0, 1, 0, 0), "rw")
    return mem


def stores(program):
    """Recognize just this bounded PL330 subset. Return half-open ranges, never DMA."""
    pc, dest, inc, width = 0, None, 0, 0
    counters = [0, 0]
    start, end, issued = None, None, 0
    rows = []
    for _ in range(65536):
        op = program[pc]
        if op == 0xBC and program[pc+1] in (0, 1, 2):
            slot = program[pc+1]
            value = word(program, pc+2)
            if slot == 0:
                assert_equal(value, 0, "source")
            elif slot == 1:
                inc = (value >> 14) & 1
                width = (1 << ((value >> 15) & 7)) * (1 + ((value >> 18) & 15))
            else:
                if start is not None:
                    rows.append((start, end, issued))
                start = end = dest = value
                issued = 0
            pc += 6
        elif op in (0x20, 0x22):
            counters[(op >> 1) & 1] = program[pc+1]
            pc += 2
        elif op in (0x38, 0x3C):
            slot = (op >> 2) & 1
            back = program[pc+1]
            if not 0 < back <= pc:
                raise ValueError("invalid back edge")
            if counters[slot]:
                counters[slot] -= 1
                pc -= back
            else:
                pc += 2
        elif op == 0x0C:
            if not (inc and width and dest is not None):
                raise ValueError("invalid store")
            dest += width
            end = dest
            issued += 1
            pc += 1
        elif op == 0x18:
            pc += 1
        elif program[pc:] == b"\x13\x34\x00\x00":
            assert_equal(counters, [0, 0], "loops complete")
            return rows+[(start, end, issued)]
        else:
            raise ValueError(f"unsupported clear instruction at {pc}")
    raise ValueError("clear decoder instruction cap")


def request(data):
    mem = setup_dma(data)
    cpu, _, path = run_cpu(mem, registers(), 0x90353028, 0x9035302C, WINS, thumb=False)
    seen(path, 0x90020098, 0x900201C4, 0x900200B0, 0x900201A4, 0x900201BE,
         0x900201FE, 0x90020200, 0x90020202)
    assert_equal([peek(cpu, CONTROL+0xD00+4*i) for i in range(4)], [0, 0, 0xA00000, BUF], "go")
    program = bytes(cpu.mem_read(BUF, 112))
    assert_equal(bytes(cpu.mem_read(BUF+112, 400)), b"\xa5"*400, "end of program")
    rows = stores(program)
    requested = [(u32(data, DESC+i), u32(data, DESC+i+4))
                 for i in range(0, 24, 8)]
    assert_equal(len(rows), 2, "non-empty requests")
    assert_equal([(lo, hi-lo) for lo, hi, _ in rows],
                 [(lo, length) for lo, length in requested if length], "decoded range lengths")
    mmio = (0xA2000034, CONTROL+32, CONTROL+40, CONTROL+44)
    assert_equal([peek(cpu, a) for a in mmio], [0xA0, 1, 0, 0xFFFFFFFF], "launch state")
    for region in mem.regions:
        if "w" in region.mode:
            region.data[:] = cpu.mem_read(region.base, len(region.data))

    # No CPU reset copy calls between the two slices are executed here.
    blocked, arm, _ = run_cpu(mem, registers(), 0x903530BC, 0x90020216, WINS, thumb=False)
    regs = [blocked.reg_read(getattr(arm, f"UC_ARM_REG_R{i}")) for i in range(15)]
    assert_equal(regs[:3], [1, CONTROL, 0], "first poll")
    _, _, edge = run_cpu(mem, regs, 0x90020216, 0x90020214, WINS)
    assert_equal(edge, [0x90020216, 0x90020218], "back edge without completion")

    mem.write(CONTROL+40, 4, 1, 0)  # modeled completion; no hardware access
    done, _, check = run_cpu(mem, registers(), 0x903530BC, 0x903530C0, WINS, thumb=False)
    seen(check, 0x900200A4, 0x90020214, 0x90020224, 0x9002022E)
    assert_equal([peek(done, a) for a in mmio], [0x80, 0, 1, 0xFFFFFFFF], "clear state")
    return rows, len(path), len(check), hashlib.sha256(program).hexdigest()


class Prepared(Bind):
    def __init__(self, data, initial):
        self.initial_services = initial
        super().__init__(data)
        self.retained = [self.mem.read(AP+offset, 4, 0) for offset in (1004, 1804)]


def verify(data):
    exact_image(data)
    rows, setup_steps, ack_steps, digest = request(data)
    assert_equal(rows, [(0x10145F60, 0x104DC070, 29379), (0x1011D040, 0x1011D408, 8)],
                 "bounded clear ranges")
    # Materialize the intersection with the six services only. No broad RAM map.
    dirty = b"\xa5"*(HI-LO)
    before = Prepared(data, dirty).retained
    assert_equal(before, [0xA5A5A5A5]*2, "constructor leaves both words alone")
    region = bytearray(dirty)
    for base, end, _ in rows:
        left, right = max(LO, base), min(HI, end)
        if left < right:
            region[left-LO:right-LO] = bytes(right-left)
    assert_equal(bytes(region), bytes(HI-LO), "full manager clear")
    p = Prepared(data, bytes(region))
    assert_equal(p.retained, [0, 0], "constructor after modeled completion")
    result = drive(p)
    return {"stock_sha256": SHA256, "cold_boot": False, "dma_completion": "modeled",
            "program_sha256": digest, "setup_steps": setup_steps, "ack_steps": ack_steps,
            "wait_back_edge": h(0x90020214),
            "zero_requests": [{"start": h(base), "end_exclusive": h(end), "stores": n}
                              for base, end, n in rows],
            "services": [h(LO), h(HI)], "word_addresses": [h(AP+o) for o in (1004, 1804)],
            "dirty_retained": [h(v) for v in before], "clear_retained": p.retained,
            **{k: result[k] for k in ("controller_modes", "foreground_stop", "steps", "pc_sha256_le32")}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stock_b", type=Path)
    print(json.dumps(verify(parser.parse_args().stock_b.read_bytes()), indent=2))
