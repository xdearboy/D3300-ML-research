# Nikon D3300 C1.02 B: original image-pbuffer creation is GPU-synchronous

The stock 480×40 warning image passes EGL validation but **its pbuffer never
returns and is not made current** in this replay. The constructor needs a
graphics completion **before** a continuous OpenVG paint batch can run.
The separate prior glyph-geometry and clear-only experiments do not satisfy
this dependency. No glyph pixels are inferred.

## Observed native path

The guarded warm fixture uses the exact known B and prior original image
allocation. It explicitly supplies an already-running graphics/platform
state, an isolated heap and an old EGL wrapper referring to the previous
verified native VG context that owns the image. The new EGL record, config
selection, context and attempted surface construction are original code; no new
pbuffer, attachment or GPU status is seeded.

1. Stock display initialization at `0x91649130` registers the display and
   its actual 30 unmodified config records at `0x100F0928`.
   Original `eglChooseConfig` at `0x916475BC`, using the exact INFO
   attributes at `0x100E0504`, picks ID 23 (`0x100F1480`) in 1,553
   instructions. Its native config record has one sample buffer and four
   samples. Original OpenVG API selection and new EGL + VG contexts complete.
2. The actual `0x91648044` image-pbuffer API accepts display, token
   `0x3096`, the real stock-created image handle `0x2403BE10` and that
   config. At `0x9164B09C` and `0x9164B0E8` the stock code verifies the
   image registration and compatible format. Null client image returns
   `0x300C`; an unregistered config returns `0x3005`. Both controls leave
   the original command count unchanged.
3. The real constructor at `0x9164A21C` takes the auxiliary multisample
   allocation branch `0x9164A58C → 0x9165A67C`. That allocator calls
   `0x9165D004` at `0x9165A6C4`; its original current-VG flush reaches
   `0x9161B72C → 0x9163F4D4`. The pending native ring keeps all 59
   earlier clear words and appends eight state/flush words, for a total of
   67. These are **not** glyphs and are not accepted by the clear-only model.
4. After 1,048 original instructions, the invocation reaches the graphics
   poll function `0x9164F74C` with offset 32 and bit value 2.
   Continuing unchanged trips the memory guard at the actual read
   `0xA1100020`, ROM `0x9164F754` (B offset `0x0162F754`). The
   previous EGL wrapper and its previous VG context are still active.
   No `eglMakeCurrent` on the new object was attempted; there was no valid
   returned pbuffer to pass.

## Minimum next evidence

- Independently establish what the **combined 67-word batch** does, including
  the observed suffix and actual bulk completion contract. Static code after
  the poll programs command address, count and an interrupt mask, then waits.
  Simulating a ready bit, reusing the 59-word model, switching to a different
  config with fewer samples, or inventing an image/context will not establish
  stock INFO behavior.
- Show that original allocation returns a multisample auxiliary surface and
  that the returned descriptor keeps the real color image's address and its
  auxiliary state. Then original `eglMakeCurrent` at `0x9164799C` must
  validate and install that very returned object, not a synthetic parameter.
- Only then capture a continuous true glyph paint/state batch. The earlier
  165-word glyph packet remains independently valid geometry, not this
  current pbuffer's rendered output. Even successful CPU paint emission
  would not establish coverage, color channels or output pixels without
  separate device/transport evidence.

## Reproducibility

Use the pinned ARM Unicorn build and genuine B described in the earlier glyph-geometry report. Run from the repository root.

```sh
export PYTHONPATH=/path/to/unpacked/unicorn-wheel:$PWD/tools
export LIBUNICORN_PATH=/path/to/pinned/arm/unicorn/build
python3 -B tools/probe_pbuffer_native.py "$D3300_B_FIRMWARE" \
  | diff -u reports/verified-pbuffer-blocker.json -
```

All tracing is local/offline with explicit executable ranges and per-slice
wall/instruction caps. This handoff contains source and normalized outputs
only; no firmware, camera access, hardware fills, IRQ injection.
