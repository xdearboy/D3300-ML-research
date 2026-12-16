#!/usr/bin/env python3
"""Read-only, bounded Rizin vs LLVM check on the owner's decoded D3300 C1.02 B."""
import argparse
import ctypes as C
import hashlib
import json
from pathlib import Path
import re
import subprocess

BASE = 0x90020000
SIZE = 23_854_986
SHA256 = "c7eb89f1a8e699fdd92c907989682d6d8746a46648436137cbd7e138f9afc3ff"


def check(ok, where):
    if not ok:
        raise ValueError(f"Unexpected result: {where}")


def norm(op):
    # The only aliases and immediate formats seen in these four windows.
    s = " ".join(op.split()).replace("#", "")
    for name, alias in [("sb", "r9"), ("sl", "r10"), ("ip", "r12")]:
        s = re.sub(rf"\b{name}\b", alias, s)
    return re.sub(r"\b0x[0-9a-f]+\b", lambda m: str(int(m[0], 16)), s)


def llvm_window(lib, image, bits, addr, end):
    triple = b"armv7-none-eabi" if bits == 32 else b"thumbv7-none-eabi"
    ctx = lib.LLVMCreateDisasmCPU(triple, b"cortex-a9", None, 0, None, None)
    check(ctx, "LLVM ARM context")
    buf = C.create_string_buffer(256)
    ops = []
    try:
        while addr < end:
            data = image[addr - BASE:min(end, addr + 4) - BASE]
            width = lib.LLVMDisasmInstruction(ctx, data, len(data), addr, buf, len(buf))
            check(width in (2, 4), f"LLVM at {addr:#x}")
            op = norm(buf.value.decode("ascii"))
            # LLVM returns signed PC-relative displacements on this API.
            if op.split()[0] in ("beq", "bl", "blx", "cbz") and op[-1].isdigit():
                head, last = op.rsplit(" ", 1)
                if re.fullmatch(r"-?\d+", last):
                    check(not (bits == 16 and head == "blx"), "untested Thumb BLX")
                    op = f"{head} {addr + (8 if bits == 32 else 4) + int(last)}"
            ops.append((addr, width, op))
            addr += width
    finally:
        lib.LLVMDisasmDispose(ctx)
    return ops


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("firmware", type=Path)
    parser.add_argument("--rizin", default="rizin")
    parser.add_argument("--llvm", default="libLLVM.so.19.1")
    args = parser.parse_args()
    with args.firmware.open("rb") as f:
        image = f.read(SIZE + 1)
    check(len(image) == SIZE and hashlib.sha256(image).hexdigest() == SHA256, "C1.02 B identity")

    lib = C.CDLL(args.llvm)
    p, s, u = C.c_void_p, C.c_char_p, C.c_uint64
    for part in ("TargetInfo", "Target", "TargetMC", "Disassembler"):
        getattr(lib, "LLVMInitializeARM" + part)()
    lib.LLVMCreateDisasmCPU.argtypes = [s, s, p, C.c_int, p, p]
    lib.LLVMCreateDisasmCPU.restype = p
    lib.LLVMDisasmInstruction.argtypes = [p, s, u, u, s, C.c_size_t]
    lib.LLVMDisasmInstruction.restype = C.c_size_t
    lib.LLVMDisasmDispose.argtypes = [p]
    lib.LLVMDisasmDispose.restype = None
    version = [C.c_uint() for _ in range(3)]
    lib.LLVMGetVersion(*(C.byref(x) for x in version))
    print("LLVM", ".".join(str(x.value) for x in version))
    print(subprocess.check_output([args.rizin, "-v"], timeout=10, text=True).strip())

    def rz(bits, commands):
        cmd = [args.rizin, "-NN", "-q", "-e", "scr.color=0", "-e", "asm.bytes=false"]
        if bits is not None:
            cmd += ["-n", "-a", "arm", "-b", str(bits), "-E", "little", "-m", hex(BASE)]
        cmd += ["-c", commands, str(args.firmware.resolve())]
        res = subprocess.run(cmd, check=True, timeout=30, text=True, capture_output=True)
        return res.stdout.strip().splitlines()

    def compare(bit, start, end, rows):
        ref = llvm_window(lib, image, bit, start, end)
        got = [(x["offset"], x["size"], norm(x["opcode"])) for x in json.loads(rows)]
        check(len(ref) == len(got), f"instruction count at {start:#x}")
        for x, y in zip(ref, got):
            check(x == y, f"decoder disagreement at {x[0]:#x}")
        print(f"{start:#010x}:{end:#010x}  {len(ref)} matched")
        return ref[-1]

    print("Default architecture, bits:", *rz(None, "e asm.arch;e asm.bits"))
    funcs, = rz(32, "aa;aflj")
    print("Mapped aa function starts:", [hex(row["offset"]) for row in json.loads(funcs)])
    depth = "e analysis.depth=1;"
    seed = "af @ 0x9163c1c0;"
    hint, call, before = rz(32, depth + seed +
        "ahl.j @ 0x915cd29c;axfj @ 0x9163c1dc;pdj 1 @ 0x9163c1dc")
    check(any(h.get("bits") == 16 and h["addr"] == 0x915CD29C for h in json.loads(hint)), "Thumb hint")
    check({"from": 0x9163C1DC, "to": 0x915CD29C, "type": "CALL"} in json.loads(call), "font CALL")
    print("Inferred Thumb; caller pdj without local hint:", json.loads(before)[0]["opcode"])
    sender, target = rz(32, depth + "ahb 32 @ 0x9163c1c0;" + seed +
                        "pdj 8 @ 0x9163c1c0;pdj 12 @ 0x915cd29c")
    check(compare(32, 0x9163C1C0, 0x9163C1E0, sender)[2] == norm("blx 0x915cd29c"), "font BLX")
    compare(16, 0x915CD29C, 0x915CD2B8, target)

    ops, refs = rz(32, depth + "af @ 0x91632c48;pdj 9 @ 0x91632ee0;axfj @ 0x91632f00")
    check(compare(32, 0x91632EE0, 0x91632F04, ops)[2] == "blx r1", "INFO indirect")
    maps, = rz(32, "omlj")
    fd, = [int(m["fd"]) for m in json.loads(maps) if m["from"] == BASE]
    copied, ramrefs = rz(32, depth + f"om {fd} 0x1003cd60 0xe02dc 0x15a70c0 r-x copied;"
                         "af @ 0x100a88e8;pdj 1 @ 0x100a8ba0;axfj @ 0x100a8ba0")
    check(json.loads(copied)[0]["opcode"] == "blx r1", "INFO in RAM alias")
    print("INFO indirect xrefs (ROM, RAM):", len(json.loads(refs)), len(json.loads(ramrefs)))

    lcd = depth + "af @ 0x902d1b80;axfj @ 0x902d1cf4"
    wrong, = rz(32, lcd)
    print("LCD xrefs under A32:", len(json.loads(wrong)))
    call, lcdops = rz(16, lcd + ";pdj 4 @ 0x902d1cec")
    check({"from": 0x902D1CF4, "to": 0x9003BE12, "type": "CALL"} in json.loads(call), "LCD CALL")
    check(compare(16, 0x902D1CEC, 0x902D1CF8, lcdops)[2] == norm("bl 0x9003be12"), "LCD BL")
    print("Two direct calls agree; INFO uses a register, not a fixed destination.")


if __name__ == "__main__":
    main()
