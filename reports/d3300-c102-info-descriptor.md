# D3300 C1.02: stock INFO descriptor setup and first dispatch

This checkpoint resolves the table and callback used after the conditional
ordinary INFO GUI path. It does not establish the first visible cold-start frame.
The [machine-readable evidence](verified-unicorn-info-descriptor.json) records
ROM/file offsets, runtime addresses and bounded execution results for exact C1.02 B.

## Static supply chain

- The boot GUI plugin entry `0x91532D28 → 0x90021124` calls `0x90021528`.
  This loads the descriptor table literal `0x91253D9C` and extra action table
  pointer `0x1011F0B4`, writes the init fields +4/+12, and calls
  `CGUICEntry` slot +4. `0x9003E8BC` keeps both values in the second setup block;
  `0x9003E9E8 → 0x9012AEC8` copies that block to `0x103851C8`.
  The descriptor pointer is read back at `0x100A8BD0` from `0x103851CC`.
- The immediately preceding creation callback (`0x9012B37C → 0x902BCCAC`)
  reads the +148 callback entry. The stock setup routine installs
  `0x9012AE55`, which dispatches to `CGUICText` slot +0x14. Actual code
  writes the two scratch pointers with `STRD` at `0x90165BC6`. It does
  not submit an LCD buffer.
- The next call at `0x9012B384` reaches the A32 descriptor initializer via
  `0x90225C9C`. It indexes 20-byte records, initializes the view descriptor
  fields, then invokes state 0/event 0. Its dispatch at `0x100A8BA0`
  uses the built-in action table below opcode 142, and the verified
  reset-copy backing for the extra table at or above 142.
- Seven conditional INFO predicate rows map to resources
  278/639/640/641/288/289/954. All seven initialize with
  `0218 0023 0025 00BB A001`, where `A001` is a state-1 transition
  with a nested event 2 on the examined static branch. Their state-1
  event 2 records all contain `0004 002E 0002`. Resource 150
  (lens-warning caption in the separately verified language tables) omits
  the `0218` action. This control does **not** prove that resource 150
  is selected by normal early INFO.

## Actual ARM fixture

| Input | Instructions | Stops before |
| --- | ---: | --- |
| Resource 278, state 0/event 0 | 49 | Extra action `0x903CBCC4` |
| Resource 278, state 1/event 2, independently seeded | 33 | Built-in action `0x100D4614` |
| Resource 150, state 0/event 0 | 49 | Built-in action `0x100D4A10` |

The guard covers reads/writes, code windows, a 512-instruction cap and
the normal wall-time cap. The missing-registry negative control stops on the
actual word read at `0x103851CC`. The scratch-pointer test separately runs
9 stock setup and 17 callback instructions; the only object writes tested
are to the two asserted fields. ARM entry uses the same guarded Unicorn
engine as the existing Thumb tests.

The registry and object/stack are seeded, not taken from a running camera.
The three dispatch runs stop **before** each first action and do not claim
that later actions, the normal event-2 transition, or a full draw are
executed. The [LCD source-buffer queue](d3300-c102-display-queue.md) is
verified independently. The point where this ordinary INFO surface is
passed to that queue, and which route physically executes first, remain open.

```sh
python3 -B tools/d3300_unicorn_info_descriptor.py "$D3300_B_FIRMWARE" \
  | diff -u reports/verified-unicorn-info-descriptor.json -
python3 -B -m unittest -v tests.test_b_thumb_caption_probe
```
