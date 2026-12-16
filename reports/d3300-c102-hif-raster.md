# C1.02 B: software glyph raster into guarded host memory

This check runs stock instructions against an exact stock component B, not a synthetic
camera screenshot. The host supplies ordinary RAM, a transform, a 64×64 software
viewport, and a bounded caller. No physical panel is modeled.

## Observed

- The full call chain is stock: HIF lookup `0x915C7CF6`, contour-to-segment conversion
  `0x915C8A16`, viewport transform `0x915CCF32`, scan dispatch `0x915CC8DE`,
  edge walk `0x915CC7DA`, scan conversion `0x915CC6D6`, and the white type-3
  compositor `0x915C9432`. Precision is 16.16 in the viewport transform.
  All addresses above denote source ROM; executed windows use the verified
  `0x915C70C0 → 0x1003CD60` RAM copy.
- The type-3 render module at `0x100E1DC8+44` contains the exact stock row callback.
  Its type-3 destination is four bytes per pixel; the descriptor and coverage
  buffers are host-seeded. This does not identify the real LCD wire format.
- I, L, and Cyrillic т each match all 4,096 pixels, including antialiasing,
  against an independent polygon/sample reference. The comparator derives HIF
  coordinates independently, applies the explicit test transform, tests
  even-odd crossings at the observed two tables' eight sample offsets, and
  compares all viewport pixels. This is not a screenshot comparison.
- Verification stops on an out-of-map destination. CPU count/time, exact access
  range restrictions and unmapped-memory/interrupt traps remain enabled; no
  out-of-range memory is mapped to rescue a failed call.
- The **released Unicorn 2.1.4 native library** passes an independent single-row
  check on the same original 32-bit pixel writer. In the bounded whole-frame
  check, its memory hooks can leave stale Thumb IT state across the next
  scanline branch. The exact bounded 64×64 fixture stops rather than writes past
  its declared destination. Using the original code and unchanged guards with
  the separately compiled [upstream Thumb correction](https://github.com/unicorn-engine/unicorn/commit/68d7ca62929e03d0b96903c890060d382d00ef0d)
  returns normally and matches the independent reference. This is an emulator
  fidelity finding, not a claim about actual device behavior.

## Run

The original C1.02 B is intentionally not included. The existing Python Unicorn
binding is sufficient; for the full check, point it to the locally built native
library with `LIBUNICORN_PATH` (a directory).

```sh
python3 -B tools/d3300_unicorn_hif_raster.py "$D3300_B_FIRMWARE" \
  | diff -u reports/verified-unicorn-hif-row.json -
LIBUNICORN_PATH=/path/to/local/unicorn-arm-build \
  python3 -B tools/d3300_unicorn_hif_raster.py "$D3300_B_FIRMWARE" --full \
  | diff -u reports/verified-unicorn-hif-raster.json -
LIBUNICORN_PATH=/path/to/local/unicorn-arm-build D3300_VERIFY_HIF_FULL=1 \
  python3 -B -m unittest -v tests.test_b_thumb_caption_probe
```

Exact local build input from [Unicorn upstream](https://github.com/unicorn-engine/unicorn)
was commit `68d7ca62929e03d0b96903c890060d382d00ef0d`, tree
`21347e1f4b6358e44711436fdd214bc35b61b2da`, fetched into a new isolated directory
and verified by Git. The local shared object digest was
`0e4f4a34c2eb44d3010a01f9af58c3df874df229488265a85b783e40aeb11410`.
The independently published [CMake 3.31.6 x86-64 wheel](https://pypi.org/project/cmake/3.31.6/#files)
matched SHA-256 `1c8b05df0602365da91ee6a3336fe57525b137706c4ab5675498f662ae1dbcec`.
Build flags (no installation target was run):

```sh
cmake -S /path/to/pinned-unicorn-source -B /path/to/local/unicorn-arm-build \
  -G 'Unix Makefiles' -DCMAKE_BUILD_TYPE=Release -DUNICORN_ARCH=arm \
  -DUNICORN_BUILD_TESTS=OFF -DUNICORN_INSTALL=OFF \
  -DUNICORN_LEGACY_STATIC_ARCHIVE=OFF -DBUILD_SHARED_LIBS=ON
cmake --build /path/to/local/unicorn-arm-build --parallel 4
```

## Still open

This is real software font rendering, with a controlled test viewport and
axis-aligned glyphs only. It does not prove when the camera requests that renderer,
whether another path renders the actual ISO footer, which buffer the LCD consumes,
or what is shown in the first physical refresh. Keep those separate from the
confirmed locale and glyph rendering paths.
