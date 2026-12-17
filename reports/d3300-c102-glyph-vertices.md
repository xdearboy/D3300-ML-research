# D3300 C1.02 B: first Russian INFO glyph through GPU vertex staging

This **separate warm CPU replay** follows the stock Russian warning's first
`О`, not the earlier image clear and not a host reconstruction of glyph
pixels. It uses the exact B image checked by SHA-256 and the source-only
checkout at `bfefd85`. The real pbuffer activation and an uninterrupted
draw call from text layout to GPU worker are **not** part of this replay.

## New evidence

1. The native layout-selected HIF offset is `0x18225` (U+041E, HIF glyph
   ordinal 677). Starting the real OpenVG cache routine `0x915CF93C` with
   that exact input reaches `0x91625968` in 8,023 original CPU instructions.
   The native append arguments carry 25 verbs and 88 IEEE float scalars:
   two moves, 21 quadratic segments and two closes. Independent HIF
   parsing yields the same 42 stored points and two contour endpoints
   (indices 17 and 41). Each observed coordinate is the matching stored
   point divided by 2048; append explicitly supplies the opening point
   as the final quadratic's endpoint for each contour.
2. Original append writes the complete verb and coordinate arrays to the
   native allocated path. The stock call `0x915CFACA → 0x91627624`
   registers a real VG font/path pair. After 8,628 original instructions,
   the constructor returns success with balanced stack. Its real glyph
   record stores HIF selector `0x18225`, path-kind 1, the native path handle
   (fixture `0x2403BD50`), origin `[0,0]` and advance `[0.90380859375,0]`,
   independently matching the signed HIF value 1851 divided by 2048.
   Registration doesn't change the earlier 59-word image-clear queue or
   any byte of the seeded, still-unmodeled image.
3. Separately, the original paint-path float selector `0x916146DC`
   configures the `0x91614690` reader. The original fill walker
   `0x916153B4` consumes the **post-registration stored path**, not host
   outline arrays; it writes 165 words to a fresh guarded command slot in
   5,790 instructions. The actual quadratic call `0x91615748` enters
   `0x916141C8`: packet `0x80000006` carries absolute start, control
   and end X/Y, six floats. The close route emits two `0x80000004` groups
   with four floats, both degenerate because the last quadratic already
   reached its contour's first point. Setup `0x45018001` switches between
   880 for the quadratic stream and 875 for the line/close stream. Every
   staged word matches an independently packed HIF-based reference
   (LE-words SHA-256 `239dae6febac7e6e25fbd9d38a0e70ce31e23a1a37e3dd2fa4ec82f6a0b2a051`).
   An empty-path control returns in 27 walker instructions, reads no
   coordinates and emits zero words; trailing sentinel slot bytes survive.
4. Original submit with this actual 165-word stream traps the declared
   unmapped read `0xA1100020`, ROM `0x9164F754`. An independent synthetic
   ready capture writes `+0x50=0x2DD00000`, `+0x54=164`: slot and count
   minus one, not execution. No IRQ, glyph coverage, destination reads by
   a device, alpha/compositing, pixel data or LCD output are inferred.

The stream from this split fill replay is **geometry**, not a complete
real frame or a complete render batch. A later continuous replay must join
the actual type-5 VG style/matrix calls, EGL image-pbuffer current binding,
real per-glyph draw wrapper and renderer submit before treating this
geometry as belonging to a particular device surface. The earlier
clear-only model rejects these 165 words and does not interpret them.

## Reproducibility

```sh
export PYTHONPATH=/path/to/unpacked/unicorn-wheel:/path/to/bfefd85/checkout/tools
export LIBUNICORN_PATH=/path/to/pinned/arm/unicorn/build
python3 -B /path/to/probe_glyph_geometry.py "$D3300_B_FIRMWARE" \
  | diff -u /path/to/verified-glyph-vertices.json -
```

The pinned build and exact B are the same as the `bfefd85` draw proof.
The accepted execution windows are declared in the harness; caps are
70,000 instructions and one second per new glyph slice. No firmware bytes
or rendering artifact are shipped with this handoff.
