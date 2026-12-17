# D3300 C1.02 B clear-only accelerator sandbox

The **CPU commands** below come from original, hash-checked B firmware
under Unicorn. The **image bytes** are produced by a narrowly scoped host
device model. No GPU/driver is accessed outside the emulator and no screen,
glyph shape, IRQ or hardware-level command interpretation has been verified.

## Independent stock producer checks

The previous `bfefd85` test reached the clear through the original top-level
image allocator. This test independently calls the original clear driver,
`0x9161D288`, with a fresh guarded ring. The four input registers are
destination, pitch in bytes, row count, and a zero/nonzero fill selector.
The base run emits precisely the same 59 words. In these runs the CPU view
of the target is read-only; no firmware CPU instruction writes image pixels.

| Zero-based index | Original CPU evidence | Changed original arguments |
| --- | --- | --- |
| 45, after `0x48000001` | `0x9161D440` fetches original destination; bank 0 route `0x9161D460–0x9161D464` writes it | `0x2DD06000 → 0x2DD22000` changes only this word |
| 47, after `0x48008001` | `0x9161D2A8–0x9161D2C4` handles 32-byte-aligned pitch; shifted pitch/4 is written at `0x9161D468–0x9161D470` with low mode bits 0 | 1920 → 1888 changes this word `0x01E00000 → 0x01D80000` and width in the extent |
| 51, first payload for `0x48310004` | `0x9161D620–0x9161D634` chooses zero or all ones; `0x9161D64C` emits the packet | Both 1 and `0x12345678` become `0xFFFFFFFF`; there is no arbitrary-color input in this subset |
| 53, third payload for `0x48310004` | `0x9161D484` subtracts one from rows; `0x9161D61C/0x9161D62C` encode `((pitch/4 - 1) << 16) OR (rows - 1)` | 40 → 39 changes only low extent bits, `0x01DF0027 → 0x01DF0026` |

The header construction is independently visible at `0x9161F3D0` and
`0x9161F404–0x9161F410`: register number shifts by 12, plus an explicit
word count and opcode family. The real parent allocator
`0x9163F690–0x9163F6A0` computes stride in bytes; its original image
descriptor separately gives 32 bits per pixel and pitch 1920. Native alternate
bank changes only words 44 and 46; native 16-byte-aligned pitch changes the
mode bits and extent. Both are deliberately unsupported, not heuristically
treated as the known layout.

## Modeled outputs and safety

Original submit captures `+0x50 = 0x2DD00000`, `+0x54 = 58` in a separate
ready fixture. The model admits exactly that command address and 59-word
packet shape, validates all invariant words and length, and decodes only
the four anchored payload fields. The command buffer is immutable and the
image is one disjoint, exact, bounded read-write region. Before and after are
independent immutable guards. Validation precedes writes.

- Original 480×40, stride 1920: 76,800 zero bytes; the full byte-vector
  SHA-256 is `e2cc2a1fa6131cf4d86faa3baf78851f35a36853e2467c257b3df9d89e85cce5`.
- Independent altered stock packet: 472 pixels, stride 1888, 39 of the
  40 declared rows in an alternate buffer, nonzero selector. It writes
  73,632 bytes of `0xFF`, preserves the last row of `0xA5`, and
  leaves the guards and command memory unchanged.
- Seven negatives are no-write failures: native alternate bank, native
  alternate pitch mode, unknown header, target in a guard, excess height,
  incorrect submit count, and unknown command slot.

The observed format and CPU math justify this deterministic model for the
known full-row clear packet. They do not establish hardware bus address
translation, actual color channel order, other modes, asynchronous timing
or interrupt behavior. The original glyph/pbuffer route remains unresolved.
No substitute glyphs or claimed stock render were produced.

## Reproduce

With the previous checkout at `bfefd85`, the pinned local ARM Unicorn
build from its HIF report, and a separately authorized B artifact:

```sh
export PYTHONPATH=/path/to/unpacked/unicorn-wheel:/path/to/checkout/tools
export LIBUNICORN_PATH=/path/to/pinned/unicorn/arm/build
python3 -B /path/to/probe_clear_device.py "$D3300_B_FIRMWARE" | diff -u /path/to/verified-clear-model.json -
```

Use the pinned ARM build because this evidence compares against the full
original draw path. Only the source, packet field observations and modeled
output hashes are in this temporary handoff; no firmware is copied.
