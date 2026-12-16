# Original INFO background edge commands

The previous INFO primitive replay observed stock contour construction,
but the first draw-side command only set graphics state. This replay passes
that real generated outline to the original fill-path walker. It verifies
what geometry the CPU actually sends to the graphics command ring.

1. Stock path format selection at `0x916146DC` installs the copied A32
   float reader from `0x91614690`. The source and scale/bias are the real
   rectangle path's earlier verified five coordinate operands.
2. Stock fill-path walker `0x916153B4` (call from `0x9161718C`) delegates
   coordinate reads to that callback and hits the original line emitter
   `0x9161415C` and final path-close writer. It consumes exactly 20
   coordinate bytes, never touching the rest of the guarded input.
3. In 784 original ARM/VFP instructions, it writes 22 original GPU
   words into the allocated command slot: header `0x45018001, 875`,
   then four `0x80000004` words each followed by two float-coordinate
   pairs. The pairs close `(-320,-240) → (320,-240) → (320,240) →
   (-320,240) → (-320,-240)`; the stock walker works in centered geometry.
4. The half-width control moves only the horizontal coordinates to ±160.
   The empty-path control reaches the return in 27 instructions and
   never writes a command word. Independent rectangle geometry/IEEE float
   packing serves as the oracle, not a copy of expected bytes from the trace.

The full address/word ledger is
[`verified-info-gpu-contour.json`](verified-info-gpu-contour.json).
This is a warm *CPU packet* test, not continued GPU execution. It does not
model how the GPU fills the rectangle, apply the view transform to device
pixels or read a displayed image.

```sh
python3 -B tools/d3300_unicorn_info_gpu_contour.py "$D3300_B_FIRMWARE"
python3 -B -m unittest tests.test_b_thumb_caption_probe
```
