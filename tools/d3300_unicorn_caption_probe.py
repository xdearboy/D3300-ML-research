#!/usr/bin/env python3
"""Run the unmodified C1.02 text-loop instruction window in Unicorn 2.1.4."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from d3300_info_boot_path import loc
from d3300_info_table_evidence import SHA256, SIZE, assert_equal, h, read
from d3300_lens_warning_evidence import read_layout
from d3300_thumb_caption_probe import (
    LIMIT, OUTPUT, START, STOP, WALL_SECONDS, Memory, ProbeFault, exact_image, seed_loop,
)


def run_cpu(memory: Memory, registers: list[int], entry: int, stop_pc: int,
            windows: tuple[tuple[int, int], ...], *, limit: int = LIMIT, interrupt=None,
            thumb: bool = True, vfp: bool = False, wall_seconds: float = WALL_SECONDS, snapshot=None, write_watch=None):
    """Guarded slices; snapshot reads, and optional (address set, list) word-store observations."""
    try:
        import unicorn as u
        from unicorn import arm_const as a
    except ImportError as exc:
        raise ProbeFault("Unicorn unavailable; use a separately authorized isolated Unicorn 2.1.4 wheel") from exc
    mode = u.UC_MODE_THUMB if thumb else u.UC_MODE_ARM
    uc = u.Uc(u.UC_ARCH_ARM, mode | u.UC_MODE_LITTLE_ENDIAN)
    uc.ctl_set_cpu_model(a.UC_CPU_ARM_CORTEX_A9)
    if vfp:
        # Model an already enabled VFP context only for explicitly scoped slices.
        uc.reg_write(a.UC_ARM_REG_C1_C0_2, 0xF << 20)
        uc.reg_write(a.UC_ARM_REG_FPEXC, 1 << 30)
    permission = {"r": u.UC_PROT_READ, "w": u.UC_PROT_WRITE, "x": u.UC_PROT_EXEC}
    pages = {}
    for region in memory.regions:
        aligned = region.base & ~4095
        end = (region.base + len(region.data) + 4095) & ~4095
        for page in range(aligned, end, 4096):
            pages[page] = pages.get(page, 0) | sum(permission[k] for k in region.mode)
    for page in pages:
        uc.mem_map(page, 4096)
    for region in memory.regions:
        uc.mem_write(region.base, bytes(region.data))
    for page, protection in pages.items():
        if protection & u.UC_PROT_EXEC and protection & u.UC_PROT_WRITE:
            raise ProbeFault(f"refusing a writable and executable page at {h(page)}")
        uc.mem_protect(page, 4096, protection)

    for idx, value in enumerate(registers):
        register = a.UC_ARM_REG_SP if idx == 13 else a.UC_ARM_REG_LR if idx == 14 else getattr(a, f"UC_ARM_REG_R{idx}")
        uc.reg_write(register, value)

    fault: list[str] = []
    trace: list[int] = []

    def stop(message: str) -> None:
        if not fault:
            fault.append(message)
        uc.emu_stop()

    def code_hook(_uc, address, size, _arg) -> None:
        if size not in (2, 4) or address & 1 or not any(lo <= address < address + size <= hi for lo, hi in windows):
            stop(f"execute outside declared CPU slice at {h(address)}")
            return
        trace.append(address)
        if snapshot is not None and address == snapshot[0]:
            _, at, count, output = snapshot
            try:
                memory.access(at, count, "r", address)
                output.append(bytes(uc.mem_read(at, count)))
            except (ProbeFault, u.UcError) as exc:
                stop(str(exc))

    def memory_hook(_uc, access, address, size, value, _arg) -> None:
        try:
            pc = uc.reg_read(a.UC_ARM_REG_PC)
            memory.access(address, size, "r" if access == u.UC_MEM_READ else "w", pc)
            if access == u.UC_MEM_WRITE and write_watch is not None and address in write_watch[0]:
                write_watch[1].append((address, size, value, pc))
        except ProbeFault as exc:
            stop(str(exc))

    def invalid_hook(_uc, _access, address, size, _value, _arg) -> bool:
        stop(f"unmapped/protected memory at {h(address)} ({size} bytes), PC={h(uc.reg_read(a.UC_ARM_REG_PC))}")
        return False

    def interrupt_hook(_uc, number, _arg) -> None:
        if interrupt is None:
            stop(f"unexpected interrupt {number}")
            return
        try:
            interrupt(_uc, a, number)
        except (ProbeFault, ValueError) as exc:
            stop(str(exc))

    uc.hook_add(u.UC_HOOK_CODE, code_hook)
    uc.hook_add(u.UC_HOOK_MEM_READ | u.UC_HOOK_MEM_WRITE, memory_hook)
    uc.hook_add(u.UC_HOOK_MEM_INVALID, invalid_hook)
    uc.hook_add(u.UC_HOOK_INTR, interrupt_hook)
    if not 0 < wall_seconds <= 1:
        raise ProbeFault("CPU time limit outside the allowed test range")
    try:
        uc.emu_start(entry | int(thumb), stop_pc, timeout=int(wall_seconds * 1_000_000), count=limit)
    except u.UcError as exc:
        raise ProbeFault(fault[0] if fault else f"Unicorn error: {exc}") from exc
    if fault:
        raise ProbeFault(fault[0])
    pc = uc.reg_read(a.UC_ARM_REG_PC)
    if pc != stop_pc:
        raise ProbeFault(f"instruction/time cap reached at {h(pc)}, expected {h(stop_pc)}")
    return uc, a, trace


def run(data: bytes, encoded: bytes, *, limit: int = LIMIT, input_override: int | None = None) -> dict:
    # Use only its memory and register declarations, not its instruction interpreter.
    fixture = seed_loop(data, encoded)
    if input_override is not None:
        fixture.r[8] = input_override
    uc, a, trace = run_cpu(fixture.mem, fixture.r, START, STOP, ((START, STOP),), limit=limit)
    pc = uc.reg_read(a.UC_ARM_REG_PC)
    consumed = uc.reg_read(a.UC_ARM_REG_R3)
    count = uc.reg_read(a.UC_ARM_REG_R4)
    assert_equal(consumed, len(encoded), "source bytes consumed")
    assert_equal(uc.reg_read(a.UC_ARM_REG_R5), count, "destination units written")
    if not 0 < count <= len(encoded):
        raise ProbeFault("output exceeds declared buffer")
    return {
        "text": bytes(uc.mem_read(OUTPUT, 2 * count)).decode("utf-16le", errors="strict"),
        "utf16_code_units": count,
        "executed_instructions": len(trace),
        "branch_taken": {
            "PL": sum((p, q) == (0x9016596C, 0x90165980) for p, q in zip(trace, trace[1:])),
            "HI": sum((p, q) == (0x90165996, START) for p, q in zip(trace, trace[1:])),
        },
        "bytes_consumed": consumed, "exit_pc": h(pc),
    }


def verify(data: bytes) -> dict:
    exact_image(data)
    study = []
    for language, index, expected, instructions in (
        ("en", 1, "Lens not attached", 204),
        ("ru", 11, "Объектив не присоединен", 286),
    ):
        _, text_at, offsets = read_layout(data, index)
        start, stop = offsets[150:152]
        got = run(data, read(data, text_at + start, stop - start))
        assert_equal(got["text"], expected, "stock caption from Unicorn instruction execution")
        assert_equal(got["executed_instructions"], instructions, "independent instruction count")
        study.append({"language": language, "resource": 150, **got})
    control = run(data, bytes.fromhex("24 87 22"))  # Stock alphabet indices 36 / 1826.
    assert_equal(control["text"], "AЖ", "synthetic mixed-width case")
    assert_equal(control["branch_taken"], {"PL": 1, "HI": 1}, "synthetic branch coverage")
    negatives = {}
    for name, args, kwargs, contains in (
        ("instruction_cap", (b"\x24",), {"limit": 1}, "cap reached"),
        ("unmapped_address", (b"\x24",), {"input_override": 0xF1000000}, "0xF1000000"),
        ("truncated_index", (b"\x80",), {}, "0x20000001"),
    ):
        try:
            run(data, *args, **kwargs)
        except ProbeFault as exc:
            if contains not in str(exc):
                raise
            negatives[name] = str(exc)
        else:
            raise ProbeFault(f"{name} did not reject the input")
    return {
        "engine": "Unicorn", "cpu_model": "Cortex-A9 (harness setting, not Nikon chip identification)",
        "input": {"size": SIZE, "sha256": SHA256},
        "start": loc(START), "stop_before": loc(STOP),
        "cases": study, "synthetic": control, "negative_controls": negatives,
        "caps": {"instructions": LIMIT, "seconds": WALL_SECONDS},
        "limits": "Original Thumb-2 loop only, with host-seeded registers and RAM. No camera boot/MMIO or LCD output.",
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("firmware", type=Path)
    args = p.parse_args()
    with args.firmware.open("rb") as file:
        try:
            print(json.dumps(verify(file.read(SIZE + 1)), indent=2, ensure_ascii=False))
        except (ValueError, ProbeFault) as exc:
            p.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
