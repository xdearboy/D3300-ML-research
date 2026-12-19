# D3300 INFO mock with rendered OpenVG lettering

This is a **host-only visual preview**. Only the custom `D3VO.RU` lettering is
rendered by the Khronos OpenVG software reference implementation. The INFO
screen and the stock “Объектив не присоединен” warning are the existing SVG
mock. No Nikon glyphs, firmware, GPU, camera, or camera measurements are used.

## Reproduce

From the repository root, use the same pinned OpenVG Reference Implementation
ZIP as [the original harness](d3300-openvg-reference-caption.md). The build tool verifies
the ZIP before using it. The generated contours are checked in, so building
the preview does not require the font file or FontTools.

```sh
python3 tools/build_d3300_openvg_ri.py /path/to/openvg-1.1-ri.zip /tmp/d3300-ri
/tmp/d3300-ri --open-sans-info > /tmp/d3300-info-caption.ppm
python3 tools/d3300_startup_preview.py --openvg-caption /tmp/d3300-info-caption.ppm > /tmp/d3300-info.svg
# Optional PNG export:
inkscape /tmp/d3300-info.svg --export-filename=/tmp/d3300-info.png --export-width=1600
```

Open the standalone SVG or PNG. The D3300 owner reported that after ON, the
first visible INFO screen already has “Объектив не присоединен” at the bottom.
That is an owner observation of the stock display order, not a measured boot
duration or a recorded hardware trace. Show that order by itself with:

```sh
python3 tools/d3300_startup_preview.py --stock-reference > /tmp/d3300-stock-info.svg
```

The proposed custom sequence starts on the first *presented* INFO frame;
accepted work that has not been presented cannot start the timer. The mock
shows no INFO beforehand, the custom label at +0 and +999 ms, and the stock
warning at +1000 ms, without replacing the INFO background or the warning
strip. Time labels are relative to the first modeled INFO presentation, not
camera power-on. 1000 ms is a design target; the restore is visible on the
first presented frame at or after that handoff, not on a dropped frame.

### Font attribution and regeneration

Open Sans Semibold v1.10, digitized data copyright © 2010–2011 Google
Corporation, Apache-2.0. See the [Debian source listing](https://sources.debian.org/src/fonts-open-sans/1.11-2/)
for the 221,328-byte `OpenSans-Semibold.ttf` and the
[packaging copyright](https://sources.debian.org/src/fonts-open-sans/1.11-2/debian/copyright/).
The local source TTF identifies itself as v1.10 and embedded Apache-2.0;
its pinned SHA-256 is `aa3b0ef53db12e3d45094030cac0e69d384e44cc5978643dd4390041cad546e2`.
The original font is not redistributed. The modification is restricted to
extracting and positioning seven glyph outlines; their license is alongside
the derived source in [d3300_open_sans.LICENSE](../tools/d3300_open_sans.LICENSE).

```sh
# Optional; requires FontTools. Compare rather than overwriting the checked-in file.
python3 tools/extract_d3300_open_sans.py /path/to/OpenSans-Semibold.ttf > /tmp/d3300_open_sans.inc
cmp /tmp/d3300_open_sans.inc tools/d3300_open_sans.inc
```

## Verification

- Real software EGL/OpenVG draws the seven outlined glyphs into a 480×40 pbuffer.
  Surface and image reads match across all 76,800 RGBA bytes; 1,716 pixels
  differ from the background, and no ink touches the buffer edge.
- Two runs produced the same PPM and standalone SVG bytes. The two custom
  frames embed the RGB pixels from the pbuffer, with no text replacement by
  the SVG viewer; the early sample and stock-warning sample embed none.
- 32 preview-related host tests passed, including first-present gates,
  the exact 1000 ms boundary, identical screen and strip geometry,
  the first stock warning, and lossless embedding of the rendered pixels.
  A PNG crop comparison confirms that only lettering pixels change between the
  first custom INFO frame and the restored warning. The original
  handwritten-caption, blank, and EGL-trace executable outputs are byte-identical.
- These results do not prove the capture, timing, pixel output or startup
  behavior of a physical Nikon D3300.
