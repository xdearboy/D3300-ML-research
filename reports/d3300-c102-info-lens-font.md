# D3300 C1.02 B: tie the warning widget to the original HIF renderer

This joins two separately tested paths: the
[parsed warning widget and its locale string](d3300-c102-info-lens-layout.md)
and the [earlier original HIF glyph rasterizer](d3300-c102-lens-caption-raster.md).
The authorized stock B file is unchanged, 23,854,986 bytes,
SHA-256 `c7eb89f1a8e699fdd92c907989682d6d8746a46648436137cbd7e138f9afc3ff`.
No firmware bytes are redistributed.

1. The real factory, called from `0x9163307C`, installs the A32
   renderer table at `0x9163B6B0`. The table is at runtime
   `0x100E0380`, backed by ROM `0x9166A6E0`. Its +0 entry is the
   callable A32 renderer `0x9163BCBC`. The construction slice took
   8 instructions. The real singleton store is `0x91633080`.
2. Actual scene bootstrap `0x916333D8` reads that singleton and calls
   `0x91621C16` → `0x915E5A0A`. In 25 instructions it writes
   renderer pointer at scene+160 and mode 2 at scene+164. The fixture
   provides a preallocated renderer and an already-selected scene;
   it does not run the full allocator, frame mode, or cold startup.
3. After the original caption writer and literal copy, the original
   metadata setter at `0x915CAC80` stores the selector pointer at
   widget+284. The original mode-2 layout adapter
   `0x915CA352` then passes the precise string, byte length, style
   and operation to the stock vtable slot, reaching its A32 entry
   in 233 instructions. Surface size 640×480 is a warm fixture
   derived separately from the actual asset's viewport.
4. Execute the original branch `0x9163BD20 → 0x9163BE6C`, starting
   from those unchanged arguments after graphics-context initialization.
   Its real locale callback uses resource 150 and selector 3 or 15.
   This retains the same original UTF-16 address and byte length and
   obtains the stock HIF pointer/length through the original registered
   callback, not a font address written into the result by the host.

| Case | UTF-16LE bytes | Original style word | Operation | Font selection |
|---|---:|---:|---:|---:|
| EN | 34 | 38 | 4 | 367 instructions |
| RU | 46 | 38 | 4 | 449 instructions |

Both select 170,957 bytes at `0x905B8470`, the exact resource
used in the independent native glyph proof. Word 38 is a verified
ABI value, not an independently measured pixel font size. The
font selection does not include glyph placement, blending, a full
INFO image or the physical LCD.

```sh
python3 -B tools/d3300_unicorn_info_lens_font.py /path/to/b860_102.bin \
  | diff -u reports/verified-info-lens-font.json -
D3300_B_FIRMWARE=/path/to/b860_102.bin python3 -B -m unittest \
  tests.test_b_thumb_caption_probe
```
