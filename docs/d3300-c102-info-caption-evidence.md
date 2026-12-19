# D3300 C1.02 B: INFO caption replay

Two Linux x86-64 runs with the same warm INFO fixture and pinned Unicorn
build compared the stock Russian warning, «Объектив не присоединен», with
`D3VO.RU`. The inputs differed only in caption text.

- **Image clear:** both runs queued the same 59 clear words and stopped at
  the first unmapped device-status read, before hardware submission. The
  pixel sentinel did not change.
- **Glyph selection:** a separate native call selected Cyrillic `О`
  (U+041E, HIF offset `0x18225`) for the stock warning and Latin `D`
  (U+0044, `0x1C41`) for the custom caption.
- **Contour staging:** a separate native CPU fill-path replay encoded the
  registered path for `О` into 165 words (21 quadratic segments, two
  closes) and the path for `D` into 134 words (12 quadratic segments,
  six explicit lines, two closes). Both staged streams matched an
  independent HIF-based oracle byte for byte; the empty-path controls
  emitted no words.

The clear words are not the glyph stream. These are isolated CPU traces,
not an uninterrupted first-INFO trace. They do not establish that the GPU
accepted or rendered either glyph, that pixels reached the LCD, or that the
caption appears during a cold boot.

Reproduction lives outside main in two pinned revisions:
[caption comparison](https://github.com/xdearboy/D3300-ML-research/blob/cd6ee7ab9ba5a55c97990491c98f340ff8de9f0f/tools/d3300_unicorn_info_caption_compare.py)
and [contour comparison](https://github.com/xdearboy/D3300-ML-research/blob/36f3853525374387025f532610a749237425b51e/tools/d3300_unicorn_info_caption_geometry_compare.py).
Use a locally authorized, already-decoded C1.02 B input and the pinned
Unicorn build described in the replay. This note ships neither firmware
nor emulator artifacts.
