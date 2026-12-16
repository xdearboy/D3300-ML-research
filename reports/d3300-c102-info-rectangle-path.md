# Ordinary INFO: stock background vector path and initial graphics commands

Two guarded instruction runs use only the exact C1.02 B bytes. Neither run
models the physical GPU or touches framebuffer memory.

1. The `0x0D` handler consumes the original phase-0 view setup. Starting
   with a registered floating-point path and available host RAM buffers,
   the firmware actually sets the opaque-paint state, clears the path with
   `0x91625730 → 0x9164C734`, and updates geometry at
   `0x91600F96 → 0x9165D570 → 0x9165D29C`. The real append at
   `0x91625968 → 0x9164D180` writes five segments and five float values
   after **936 traced ARM/Thumb instructions**. The coordinates
   `[-320, -240, 320, 240, -320]` match the independent centered rectangle
   oracle. The segment bytes are `02 06 08 06 00` (move, three axis-aligned
   lines, close) using the original ROM table. Bytes outside the exact
   payload remain at their sentinels; a matching-size cache skips append.
2. The generated path, segment buffer, coordinate buffer and real
   settings are then passed to the firmware's known later draw ABI.
   The dispatch `0x91625FA4 → 0x91616D08` is executed in a separately
   seeded active graphics context. It emits exactly **`0x4501C001, 0`**
   to modeled command RAM, moving the write index from 0 to 2 after
   **169 traced instructions**. The registry's unregistered-handle control
   gets stock error `0x1000` without changing command RAM.

A cross-copy relative branch at input ROM `0x9164D270` executes at its
verified relocated PC. It enters the independent kernel copy at runtime
`0x1001EF0C`, backed by ROM `0x915A9264`, and reaches stock A32 memory
copy `0x90274BBC`. Following that branch only in ROM coordinates would
incorrectly select the next veneer.

If room for two command words is withheld, the original `0x9161853C`
branch enters the submission helper at `0x91613764`. The original
`0x9164F754` then polls device status at register offset `+0x20`.
The harness stops with a guarded read fault: `0x31000020` is a synthetic
sentinel, **not** an address measured on the Nikon. No status was returned
to the firmware and no device was accessed. That register belongs to the
graphics-command path, not the separate LCD layer / VSync driver.

This demonstrates an actual stock producer preparing a draw, not proof of
paint execution, a completed render, the backing swap, a first visible
frame, or the natural power-on event sequence. The staged two words are
initial graphics state, not a rectangle command stream on their own. The
seeded registry and flags do not claim to reconstruct physical initialization.

```sh
python3 -B tools/d3300_unicorn_info_rectangle_path.py "$D3300_B_FIRMWARE" \
  | diff -u reports/verified-info-rectangle-path.json -
```
