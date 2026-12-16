# Nikon D3300 C1.02 B: Rizin or LLVM for the INFO path?

Use Rizin for finding callers and following direct mixed-mode branches. Keep
the explicit-mode LLVM decoder as a cross-check, and keep the descriptor
fixture for indirect calls. **Neither decoder recovered the first INFO action
from its instruction alone.** No camera execution or new boot claim here.

## What was measured

Linux x86-64, [Rizin 0.9.1](https://github.com/rizinorg/rizin/releases/tag/v0.9.1)
static build and [LLVM 19.1.7 C disassembler](https://llvm.org/doxygen/group__LLVMCDisassembler.html).
The owner-supplied, read-only B component is 23,854,986 bytes,
SHA-256 `c7eb89f1a8e699fdd92c907989682d6d8746a46648436137cbd7e138f9afc3ff`.
Locations are ROM addresses, not offsets, unless noted. The cases were
selected from the existing stock checkpoints, **not** discovered blind.

On this host the default raw open selected x86/64. With ARM32 little-endian
and mapping at `0x90020000` supplied, basic `aa` listed one function, at
`0x90020000`, not the test sites. A separate unseeded `aaa` run on this
mapping hit the 90-second cap (1,600,000 KiB address-space limit); its
coverage is unknown, not zero. The focused runs use fresh sessions, `analysis.depth=1` and explicit seeds.

| Checkpoint | Focused result |
| --- | --- |
| [Font registration](verified-unicorn-hif-glyph.json) | Starting at the **basic block** `0x9163C1C0`, `af` emits the CALL from `0x9163C1DC` to `0x915CD29C` and infers 16-bit mode at the target, without a target hint. |
| [INFO action](d3300-c102-info-descriptor.md) | From `0x91632C48`, both decode `BLX R1` at `0x91632F00`. Rizin reports no outgoing reference there, even after mapping the copy and analyzing `0x100A88E8` with the call at `0x100A8BA0`. The existing resource 278/state 0/event 0 fixture supplies the missing registry and resolves `0x903CBCC4`; this is **not** the other indirect call at `0x91632CC8`. |
| [LCD queue](d3300-c102-display-queue.md) | With seed `0x902D1B80` in Thumb mode, Rizin emits a CALL from `0x902D1CF4` to `0x9003BE12`. The same seed in ARM32 mode gives no such reference. |

**A misleading caller listing:** after `af @ 0x9163c1c0` in ARM32 mode,
`axfj @ 0x9163c1dc` had the right CALL but `pdj 1 @ 0x9163c1dc` and the
text of `axt @ 0x915cd29c` showed `add r6, r5`. Plain `pd` showed BLX.
Explicitly setting `ahb 32 @ 0x9163c1c0` before analysis made the views
agree while retaining the inferred Thumb target. Check the source mode
before trusting a cross-reference's rendered instruction.

With that correction the two decoders agreed on **33/33 instructions**
across the four selected windows (8 caller, 12 callee, 9 INFO, 4 LCD).
The check compares address, width, mnemonic and operands after reconciling
register aliases, number formats and PC-relative branch notation. LLVM
was given the mode for every window. This is neither a speed comparison
nor an estimate of correctness over the full image.

## Reproduce locally

Use the pinned component and a preverified Rizin binary. The official
`rizin-v0.9.1-static-x86_64.tar.xz` had SHA-256
`9102249a9f0b6319c5334a2e5cf8d9cc3f2035e1d3def027c41f6a90f647e8cf`,
checked against the [release metadata](https://api.github.com/repos/rizinorg/rizin/releases/tags/v0.9.1).
The [script](../tools/d3300_rizin_llvm.py) requires only Python 3, Rizin
and a local ARM-enabled LLVM 19 shared library.

```sh
python3 -B tools/d3300_rizin_llvm.py "$D3300_B_FIRMWARE" \
  --rizin /path/to/bin/rizin --llvm libLLVM.so.19.1
```

No firmware or disassembly dump is included. This does not establish a
specific startup sequence, actual pixels on the LCD, or camera compatibility.
