#!/usr/bin/env python3
"""Bounded Thumb-2 instruction probe for the stock D3300 C1.02 text loop.

Not a boot emulator. Reads original instruction bytes and executes only the
implemented instruction subset in a Python CPU/isolated-memory model.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
import time
from dataclasses import dataclass
from pathlib import Path

from d3300_info_boot_path import loc, signed
from d3300_info_table_evidence import SHA256, SIZE, assert_equal, h, read
from d3300_lens_warning_evidence import CODE_UNITS, read_layout

START, STOP = 0x90165964, 0x90165998
PAYLOAD, LENGTH, OBJECT, OUTPUT = 0x20000000, 0x20001000, 0x20002000, 0x20003000
MASK = 0xFFFFFFFF
LIMIT, MAX_PAYLOAD, WALL_SECONDS = 4096, 128, 0.25


class ProbeFault(RuntimeError):
    pass


@dataclass
class Region:
    base: int
    data: bytearray
    mode: str


class Memory:
    def __init__(self) -> None:
        self.regions: list[Region] = []

    def map(self, base: int, data: bytes, mode: str) -> None:
        if not (0 <= base < base + len(data) <= 1 << 32):
            raise ProbeFault("memory region out of range")
        if any(max(base, r.base) < min(base + len(data), r.base + len(r.data)) for r in self.regions):
            raise ProbeFault("overlapping memory regions")
        self.regions.append(Region(base, bytearray(data), mode))

    def access(self, address: int, size: int, mode: str, pc: int) -> tuple[Region, int]:
        for region in self.regions:
            offset = address - region.base
            if 0 <= offset <= len(region.data) - size and mode in region.mode:
                return region, offset
        raise ProbeFault(f"undeclared {mode} at {h(address)} ({size} bytes), PC={h(pc)}")

    def read(self, address: int, size: int, pc: int, mode: str = "r") -> int:
        region, offset = self.access(address, size, mode, pc)
        return int.from_bytes(region.data[offset:offset + size], "little")

    def write(self, address: int, size: int, value: int, pc: int) -> None:
        region, offset = self.access(address, size, "w", pc)
        region.data[offset:offset + size] = (value & ((1 << (8 * size)) - 1)).to_bytes(size, "little")


class Thumb:
    """Small opcode decoder, not a PC-address switch or a string extractor."""

    def __init__(self, memory: Memory, start: int = START) -> None:
        self.mem = memory
        self.r = [0] * 15
        self.pc = start
        self.n = self.z = self.c = self.v = False
        self.steps = 0
        self.branches = {"PL": 0, "HI": 0}

    def nz(self, result: int) -> int:
        result &= MASK
        self.n, self.z = bool(result >> 31), result == 0
        return result

    def step(self) -> None:
        pc, r, m = self.pc, self.r, self.mem
        a = m.read(pc, 2, pc, "x")
        self.pc += 2
        self.steps += 1
        if a & 0xF800 in (0xE800, 0xF000, 0xF800):
            b = m.read(pc + 2, 2, pc, "x")
            self.pc += 2
            self.wide(pc, a, b)
        elif a & 0xFE00 == 0x1C00:  # ADDS Rd,Rn,#imm3
            left, right = r[(a >> 3) & 7], (a >> 6) & 7
            result = left + right
            r[a & 7] = self.nz(result)
            self.c = result > MASK
            self.v = bool((~(left ^ right) & (left ^ result)) & (1 << 31))
        elif a & 0xF800 == 0x6800:  # LDR Rt,[Rn,#imm5*4]
            ea = (r[(a >> 3) & 7] + 4 * ((a >> 6) & 31)) & MASK
            r[a & 7] = m.read(ea, 4, pc)
        elif a & 0xFFC0 == 0x4280:  # CMP Rn,Rm
            left, right = r[a & 7], r[(a >> 3) & 7]
            diff = left - right
            self.nz(diff)
            self.c = left >= right
            self.v = bool(((left ^ right) & (left ^ diff)) & (1 << 31))
        elif a & 0xF000 == 0xD000 and (a >> 8) & 15 in (5, 8):
            name = "PL" if (a >> 8) & 15 == 5 else "HI"
            take = not self.n if name == "PL" else self.c and not self.z
            if take:
                self.pc = pc + 4 + 2 * signed(a & 255, 8)
                self.branches[name] += 1
        else:
            raise ProbeFault(f"unsupported Thumb opcode {a:04x} at {h(pc)}")

    def wide(self, pc: int, a: int, b: int) -> None:
        r, m = self.r, self.mem
        op, rn, rt, rm = a & 0xFFF0, a & 15, b >> 12, b & 15
        if op in (0xF810, 0xF830, 0xF820) and (b & 0xFC0) == 0 and 15 not in (rn, rt, rm):
            ea = (r[rn] + (r[rm] << ((b >> 4) & 3))) & MASK
            if op == 0xF820:
                m.write(ea, 2, r[rt], pc)  # STRH register offset
            else:
                r[rt] = m.read(ea, 1 if op == 0xF810 else 2, pc)
            return
        if op in (0xF890, 0xF8D0) and 15 not in (rn, rt):  # positive LDRB/LDR imm12
            ea = (r[rn] + (b & 0xFFF)) & MASK
            r[rt] = m.read(ea, 1 if op == 0xF890 else 4, pc)
            return
        rd = (b >> 8) & 15
        imm5 = (((b >> 12) & 7) << 2) | ((b >> 6) & 3)
        if b & 0x8030 == 0 and 15 not in (rd, rm):  # LSL aliases / shifted operands
            operand = (r[rm] << imm5) & MASK
            if a == 0xEA5F:  # LSLS.W
                if imm5:
                    self.c = bool(r[rm] & (1 << (32 - imm5)))
                r[rd] = self.nz(operand)
                return
            if op in (0xEB00, 0xEA40) and rn != 15:  # ADD.W or ORR.W, flags unchanged
                r[rd] = ((r[rn] + operand) if op == 0xEB00 else (r[rn] | operand)) & MASK
                return
        if a & 0xFBF0 == 0xF000 and rd != 15 and rn != 15 and not (b & 0x8000):
            immediate = (((a >> 10) & 1) << 11) | (((b >> 12) & 7) << 8) | (b & 255)
            if immediate < 256:  # only the unrotated ThumbExpandImm case used here
                r[rd] = r[rn] & immediate
                return
        raise ProbeFault(f"unsupported Thumb-2 opcode {a:04x} {b:04x} at {h(pc)}")

    def run(self, stop: int = STOP, limit: int = LIMIT) -> None:
        deadline = time.monotonic() + WALL_SECONDS
        while self.pc != stop:
            if self.steps >= limit or time.monotonic() > deadline:
                raise ProbeFault("instruction/time cap reached before exit")
            if not START <= self.pc < STOP or (self.pc & 1):
                raise ProbeFault(f"execution outside declared Thumb slice at {h(self.pc)}")
            self.step()


def exact_image(data: bytes) -> None:
    if len(data) != SIZE or hashlib.sha256(data).hexdigest() != SHA256:
        raise ValueError("expected exact stock D3300 C1.02 decoded B component")


def seed_loop(data: bytes, encoded: bytes) -> Thumb:
    """Seed only the pure loop's entry state; no camera boot state is modeled."""
    if not 0 < len(encoded) <= MAX_PAYLOAD:
        raise ValueError("bounded probe expects 1..128 encoded bytes")
    memory = Memory()
    memory.map(START, read(data, START, STOP - START), "x")
    memory.map(CODE_UNITS, read(data, CODE_UNITS, 1 << 16), "r")
    memory.map(PAYLOAD, encoded, "r")
    memory.map(LENGTH, struct.pack("<I", len(encoded)), "r")
    memory.map(OBJECT, struct.pack("<II", 0, OUTPUT), "r")
    memory.map(OUTPUT, bytes(len(encoded) * 2), "rw")
    cpu = Thumb(memory)
    cpu.r[0], cpu.r[2], cpu.r[7], cpu.r[8] = OBJECT, LENGTH, CODE_UNITS, PAYLOAD
    return cpu


def probe(data: bytes, encoded: bytes) -> dict:
    cpu = seed_loop(data, encoded)
    cpu.run()
    assert_equal(cpu.r[3], len(encoded), "source bytes consumed")
    assert_equal(cpu.r[4], cpu.r[5], "destination units written")
    raw = b"".join(cpu.mem.read(OUTPUT + j * 2, 2, cpu.pc).to_bytes(2, "little") for j in range(cpu.r[4]))
    return {
        "text": raw.decode("utf-16le", errors="strict"),
        "utf16_code_units": cpu.r[4],
        "executed_instructions": cpu.steps,
        "branch_taken": cpu.branches,
        "bytes_consumed": cpu.r[3],
        "exit_pc": h(cpu.pc),
    }


def verify(data: bytes) -> dict:
    exact_image(data)
    cases = []
    for language, index, expected in (("en", 1, "Lens not attached"), ("ru", 11, "Объектив не присоединен")):
        _, text_at, offsets = read_layout(data, index)
        start, stop = offsets[150:152]
        got = probe(data, read(data, text_at + start, stop - start))
        assert_equal(got["text"], expected, "stock caption from instruction execution")
        cases.append({"language": language, "resource": 150, "payload_rom": h(text_at + start), **got})
    assert_equal(cases[0]["branch_taken"]["PL"], cases[0]["utf16_code_units"], "EN tests one-byte decode")
    if not 0 < cases[1]["branch_taken"]["PL"] < cases[1]["utf16_code_units"]:
        raise ProbeFault("RU case did not exercise both index widths")
    return {
        "input": {"size": SIZE, "sha256": SHA256},
        "cpu": "bounded ARM Thumb-2 opcode interpreter",
        "start": loc(START), "stop_before": loc(STOP),
        "caps": {"instructions": LIMIT, "seconds": WALL_SECONDS},
        "cases": cases,
        "limits": "Seeded text loop only; no whole function, reset, RTOS, MMIO, or actual LCD renderer.",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("firmware", type=Path)
    args = parser.parse_args()
    with args.firmware.open("rb") as file:
        try:
            print(json.dumps(verify(file.read(SIZE + 1)), ensure_ascii=False, indent=2))
        except (ValueError, ProbeFault) as exc:
            parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
