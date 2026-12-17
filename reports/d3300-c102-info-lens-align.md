# D3300 C1.02 B: native positions for the original warning line

The earlier [caption crop](d3300-c102-info-lens-line.md) intentionally
chose host alignment. This follows the actual parsed stock widget and
executes the stock layout; the measurements below supersede that
illustration's centered placement.

1. Stock widget getters at `0x915D2232` and `0x915D2312` return
   secondary alignment `(1,6)` and size `416×40`, respectively.
   `0x9163CC4C..0x9163CCB0` takes the stock branch that adds 64 to the
   renderer's internal width. Original A32 `0x9163B8A4`, A32 option
   branches, and Thumb setters generate a descriptor with `480×40`,
   whole-pixel placement, and alignment modes `[0,0]`. The native mask
   is derived from the earlier captured renderer metadata, not assumed.
2. Stock UTF-16 descriptor setter `0x9030DC74` copies the original
   locale result into preallocated guarded RAM. Native paragraph
   `0x902F8C28` measures every glyph. A read-only observation at
   `0x902F8FBE` captures its actual matrix before the draw-or-measure
   branch. All positions use the previously verified 27×36 scale.
3. Independently accumulating the HIF advances and rounding each
   cumulative origin up matches all original X coordinates exactly.
   Changing only horizontal alignment yields the different, stock
   computed centered geometry; both controls use the same text.

| Text | Stock local origins | First local X / bottom-up Y | Center control first X | Native measure instructions |
|---|---:|---:|---:|---:|
| EN | 17 | 0 / 11 | 105 | 21326 |
| RU | 23 | 0 / 11 | 35 | 32307 |

This is a warm measurement with actual widget fields and locale, an
explicit local origin and identity incoming matrices. The optional crop
uses these exact local origins and original software HIF alpha on the
host. It is not a proof of the enclosing renderer/GPU stack, blending,
the physical display, camera startup or a custom caption on hardware.

```sh
python3 -B tools/d3300_unicorn_info_lens_align.py /path/to/b860_102.bin \
  | diff -u reports/verified-info-lens-align.json -

# Requires the same checked full HIF Unicorn runtime as the prior raster report.
python3 -B tools/d3300_unicorn_info_lens_align.py /path/to/b860_102.bin \
  --output-dir /existing/output_dir
```
