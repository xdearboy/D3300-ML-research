# Nikon D3300 C1.02: native warning draw reaches the accelerator

**Result:** original B code routes the first glyph of the real Russian INFO
warning into OpenVG and allocates its stock image. The firmware queues the
image clear, but the device never executes it. This is not a warning bitmap,
first frame, full camera boot or evidence of the physical LCD output.

## What ran and what was supplied

The exact stock 23,854,986-byte B input and its SHA-256, numeric coordinates,
instruction counts and full command words are recorded in
[verified-info-lens-draw.json](verified-info-lens-draw.json). The probe uses the
previously verified Russian locale, warning asset, style and paragraph
[positions](d3300-c102-info-lens-align.md). Only original declared instruction
ranges are executable. Synthetic writable memory includes the stock malloc
allocator's host heap, stack, known driver state, three command slots and one
aggregate 76,800-byte image initialized to `0xA5`. The complete state of a
power-on camera is not supplied: seeded objects and these separate guarded
slices establish the interface, not an end-to-end power-on event chain.

| Observed original behavior | Evidence |
| --- | --- |
| OpenVG object and registry creation | A32 entry ROM `0x91638874`, 753 instructions. The previous display binding accepts the resulting context and the stock-model 640×480, 32-bit, pitch-2560 surface descriptor. Its front target `0x2F911400` is separate from the text image. |
| Real paint, glyph-cache and font registry | `0x915CF85E` uses original constructors and heap; the paint subtype is 6912. `0x915CFE70` registers a native 128-glyph font. The signed type-5 descriptor selected by `0x915CB4EC` is `[5,480,-40,0,0]`, not a software pixel pointer with stride. |
| Real image and clear request | A32 draw branch `0x9163CB24` calls at `0x9163CB70`; real allocation yields format 1 and a 480×40×32-bit image with pitch 1920. `0x9161D288` clears to 0 by emitting 59 GPU words. The group beginning `0x48000001` carries `0x2DD06000`; the `0x48310004` group carries `0x01DF0027` (479,39). These words are separate from the image and from the stock-model front target. |
| Russian warning dispatches a glyph | Starting at `0x902F8C28` without the measurement destination selects the OpenVG type-5 branch at `0x915CB724`; 1,311 original instructions reach `0x915CFC66`. The first character is U+041E and the native selected HIF record offset `0x18225` matches the independent parser. Stop is before hardware glyph execution. |
| Unmodeled hardware traps without overwriting the image | A real submission starting at `0x916185D8` first reads 4 bytes at `0xA1100020` from ROM `0x9164F754` (file offset `0x0162F754`). The guard rejects it. A separate prior submit helper seeded with a synthetic ready register records `0xA1100050 = 0x2DD00000` and `0xA1100054 = 58` (count minus one), not successful device work. All 76,800 image bytes remain the seeded sentinel. |

## Smallest device model that would change the conclusion

1. Provide the declared command aperture only, not a permissive MMIO space.
   Model the ready/status read and take bounded command memory only from the
   declared buffer/address and `count+1` words. Reject unknown packets, ranges
   and accesses rather than guessing.
2. Independently establish the emitted clear packet's address translation,
   pitch/format, extent and color semantics. Have the modeled device, not a
   host shortcut at the firmware callsite, write only the declared 480×40
   image. Prove exact pixel bytes, unchanged guards and effect of a changed
   supplied color or extent.
3. Exercise the [already traced IRQ 159 path](d3300-c102-info-gpu-irq.md) with
   a modeled completion only after device work: mask at `+0x0C`, interrupt
   status at `+0x14`, acknowledgement at `+0x10`, signal to `A3DSEM`.
   The current evidence uses an injected completion status in that separate
   harness; the accelerator has not generated it.
4. Continue at the original EGL OpenVG-image pbuffer branch
   `0x9163CBB0 → 0x91648044`, with the known text image, then the real glyph
   path at `0x915CFC66`. The separate ready capture is not enough to claim
   either pbuffer activation or a glyph command, much less displayed pixels.

No public GPU packet specification, verified scanout image or cold-start
trigger is established by this checkpoint. Do not substitute a synthetic draw
for stock output or connect a device to test it.

## Reproduce

Use the pinned local ARM Unicorn build described in
[the HIF raster report](d3300-c102-hif-raster.md). The published 2.1.4 Python
wheel alone fails earlier on an undeclared CPU write at `0x00000048`, PC
`0x9030DCA0`; that engine discrepancy is distinct from the real GPU boundary
reported with the pinned build. No stock bytes or rendered images are tracked.

```sh
export D3300_B_FIRMWARE=/path/to/authorized/b860_102.bin
export PYTHONPATH=/path/to/unpacked/unicorn-wheel
export LIBUNICORN_PATH=/path/to/local/unicorn-arm-build
python3 -B tools/d3300_unicorn_info_lens_draw.py "$D3300_B_FIRMWARE" \
  | diff -u reports/verified-info-lens-draw.json -
D3300_VERIFY_HIF_FULL=1 python3 -B -m unittest -q \
  tests.test_b_thumb_caption_probe tests.test_b_info_boot_path \
  tests.test_b_info_table_backing tests.test_b_lens_warning_evidence
```
