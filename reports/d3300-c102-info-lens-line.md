# D3300 C1.02 B: native warning fit and integrated host crop

This continues the [stock font scale](d3300-c102-info-lens-scale.md)
and runs genuine instructions over the text actually produced by INFO.
Both EN and RU go through the stock formatter, real parsed warning
widget, renderer selection, and stock HIF metric and fit routines.

The native parent/child coordinate calculation bounds the warning
object at `(106,430)` with size `416×40` in a `640×480` scene asset.
The early native preparation supplies the 27×36 font scale. The
test context is initialized with that scale, a primitive horizontal
matrix, zero extra tracking and a bounded one-entry glyph cache. It is
a warm fixture: camera boot and scene context creation are not replayed.

* Original fit function `0x902F8B24` calls its stock veneer
  `0x90225CC4` into the metric path `0x915CB916`. It resolves the loaded
  stock HIF's glyph index and returns its own native signed advance from
  `0x915C7ADE`. Space is covered: it has an advance but no outline.
* Independent segmented-table parsing reconstructs each advance, using
  either a per-glyph signed field or the appropriate font-header default.
  A separate prefix sum matches the stock consumed count and width with
  the actual box and a half-width control. Fixed-point comparisons are exact.

| Stock text | At 416 | 16.16 extent | At 208 |
|---|---:|---:|---:|
| `Lens not attached` | 17/17 | 16956864 | 14/17 |
| `Объектив не присоединен` | 23/23 | 25939872 | 12/23 |

The optional transparent crops feed native glyph outlines through the
original software rasterizer into bounded host RAM. Every glyph's X
position uses those native advances, including subpixel position and
spaces. The preview chooses a centered line/baseline and merges alpha
on the host; it does not claim the stock scene's final anchor, clipping,
blend, GPU operations or display output. No full-camera screenshot,
custom display support, or power-on timing is established.

```sh
# Stock lines and known input: official Unicorn wheel suffices.
python3 -B tools/d3300_unicorn_info_lens_line.py /path/to/b860_102.bin

# Full software raster uses the previously checked Unicorn build, see raster report.
python3 -B tools/d3300_unicorn_info_lens_line.py /path/to/b860_102.bin \
  --raster --output-dir /existing/output_dir \
  | diff -u reports/verified-info-lens-line.json -
```
