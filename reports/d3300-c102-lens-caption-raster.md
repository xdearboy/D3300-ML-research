# Native glyph rasters for both stock lens-warning captions

**C1.02 B:** 23,854,986 authorized stock bytes; SHA-256
`c7eb89f1a8e699fdd92c907989682d6d8746a46648436137cbd7e138f9afc3ff`.
Addresses below are ROM aliases unless otherwise stated. No firmware,
caption bitmap or extracted font travels with this proof.

The original `CGUICText` locale lookup at `0x90165AE8`, through
`0x90165904`, independently returns selector 3 `Lens not attached` and
selector 15 `Объектив не присоединен`. Both choose resource 150 and HIF
`0x905B8470` with actual size `0x29BCD`. This proves locale resource
selection under a seeded call, not that the normal INFO draw scene
dispatches it.

For each of the 24 distinct visible letters, the original HIF routines,
relocated into the authentic GUI RAM address window, look up the codepoint,
expand its stock curve points, transform the path, and blend pixels into
a host-owned 64×64 rectangle. This works through `0x915C7CF6`,
`0x915C8A16`, `0x915CCF32`, then scan, coverage and row blend at
`0x915CC8DE`, `0x915CC7DA`, `0x915CC6D6` and `0x915C9432`.
Curved glyphs exercise original arithmetic at `0x915CD808..0x915CD83B`
and `0x915CD8B4..0x915CD92B`, using the stock fixed-point literal at
`0x915CDB2C`. Access is guarded, calls are capped at 0.75 s and 120,000
instructions and any unexpected code or MMIO fails.

The path builder delivers exact coordinates from a second original
glyph-reader route. An independent quadratic polygon scan based on
those points then checks visible area and sampled coverage, not
byte-exact antialias rounding: observed worst errors are 2.067% and
5.78% respectively. Stock frame hashes, exact numeric bounds and
instruction traces for every letter are in the adjacent JSON ledger.
The Latin/Cyrillic o, c and e pairs have equal stock bitmap digests.
Four spaces are accounted for in the captions but carry no glyph raster
in this fixture. The regression compares the full structured report.

```sh
# STOCK_B is a locally supplied matching component B. Use the upstream-fixed
# ARM native library (see d3300-c102-hif-raster.md) plus Python bindings.
python3 -B tools/d3300_unicorn_lens_caption_raster.py "$STOCK_B"
D3300_B_FIRMWARE="$STOCK_B" D3300_VERIFY_HIF_FULL=1 \
  python3 -B -m unittest -q \
  tests.test_b_thumb_caption_probe.StockProbeTests.test_unicorn_stock_lens_caption_glyphs
```

The transform, destination and graphics context here are diagnostic.
There is no demonstrated stock phrase layout or stock INFO-frame text
edge, actual GPU production, LCD scanout or cold boot.
