# D3300 C1.02: ordinary INFO uses a GPU-owned LCD source

The conditional ordinary INFO setup selects LCD layer **1** and draw-area
type **3** (`CDPCNGPUDrawAreaManager`). The source accessor now has both an
independently traced producer and a guarded original-instruction test.
[Address and execution ledger](verified-unicorn-info-gpu-source.json).

## Layer identity and boot-facing configuration

- `CSTBLInfoView` calls `0x901FAEFA → 0x902677DC` with mode 1,
  display 0. On an empty layer slot the routine selects the real LCD
  controller +0x14 (`0x902D4532`) with `r1=1, r2=3`. The actual
  Thumb caller reaches that method in 40 instructions in the guarded
  fixture. On successful allocation the controller stores the layer at
  object +36. The `CDPCNLayer` factory installs the area manager at +48:
  type 3 reaches `0x900F8EE6 → 0x900F8ED4` and stock GPU vtable
  `0x91532AD4`. Types 1 and 2 have different constructors; those
  accessors are not substituted.
- GUI view index 0 is distinct from LCD layer 1. Ordinary INFO passes
  0 to `CGUICEntry` slot +0x1C. Its lookup records that byte in
  `CGUICView+48`; the parent surface constructor preserves it at
  +100 and the child inherits it. Thus this path's local composition
  callback has the device index used in the
  [DPCN command fixture](d3300-c102-info-lcd-dispatch.md).
- The ordinary INFO payload constructor writes GUI mode 4 at +56, and the
  stock view sender copies the byte to the `0x00063402` setup payload at
  +76. In the receiver the TBB case 2 calls `CGUICView` via its secondary
  slot +0x10. That slot's thunk reaches `0x900EF88E`; the decoded transfer
  at `0x900EFA20 → 0x9012EC02` initializes each child's +256. This closes
  the previous unknown mode source for the successful ordinary INFO path.
  It does not show when the hardware reaches this path after the switch.

## Source-word path and controls

1. GPU +0x18 calls the stock state machine. At
   `0x90154642 → 0x9029E940`, the function with stock diagnostic label
   `DrawBufferSwap` asks the graphics query for attribute `0x3110`.
   The A32 helper at `0x9164AD74` selects a word from surface +88 or
   +92 and writes it to the caller output. This is established from the
   actual selector, not an assumed public EGL extension name or a claim
   about which buffer represents the physical panel.
2. GPU `0x90154650` copies that output to manager+12 (the renderer
   subobject starts at manager+4). The real +0x2C accessor
   `0x900F900A → 0x90154678` returns a pointer there.
3. `CDPCNLayer`'s `0x902E4A7C` stores that descriptor pointer at +16
   and returns the layer record at +8. A zero source clears pending
   source bit 4; a nonzero source preserves it. The lower stock driver
   reads the same first word when its independently verified gates permit
   source enqueue.

The fixture executes the stock mode constructor and copy (34 + 3
instructions), GPU initialization (42), both source selector sides
(37/35), the GPU store (8) and the typed layer accessor (16).
An empty source clears the flag (19); the unrecognized query attribute
returns a stock error and does not overwrite the output. The host supplies
the GPU surface record with two opaque values that have no mapped pixel
bytes. It composes confirmed instruction slices, not a single live boot.

The [graphics-pool follow-up](d3300-c102-info-gpu-pool.md) resolves how
the two source values reach the actual graphics descriptor. A coherent
stock-render-to-display test still needs a verified GPU draw to a selected
buffer. The source-word fixture does not show a visible INFO composite.

```sh
python3 -B tools/d3300_unicorn_info_gpu_source.py "$D3300_B_FIRMWARE" \
  | diff -u reports/verified-unicorn-info-gpu-source.json -
python3 -B -m unittest -q tests.test_b_thumb_caption_probe
```
