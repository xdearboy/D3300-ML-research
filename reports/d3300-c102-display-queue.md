# D3300 C1.02 B: display-driver buffer submission

## Verified

In guarded Unicorn, the original `CDPCNLCDCtrl` +0x6C method at
`0x902D44D2` follows `0x902D1F6E → 0x902D1B80 → 0x9003BE12`. RTTI
and the vtable word at `0x91516AAC` independently identify the method.
`0x9003BE3C` loads the string family base and `0x9003BE40` adds 14,
selecting the exact embedded name `DispChangeSrcBuf` at `0x91281D6B`.

On the tested source-only update, the stock driver stages the frame pointer
and completion cookie at `0x1031AA80` via `0x9003BEC6`. It calculates
the frame bounds through `0x9003BD34`. The event call at `0x9003BEEE`
crosses the original ARM veneer into the relocated kernel interface at
`0x10039D58` (ROM `0x915C40B0`) and stock `svc #6` at `0x10036D70`
(ROM `0x915C10C8`). Its packed argument block is
`(fixture flag handle 0x31, stock mask 0x8)`; the mask matches the
ROM word at `0x91281BA4`.

| Fixture | Observed result |
|---|---|
| Driver entry | 155 instructions, return 0, original lock → set-event call → unlock |
| LCD controller entry | 293 instructions, return 0xF000000C, same queued frame and event |
| Driver unavailable / null source | Return -6 / -1; no queue write or event |
| Modeled wake failure | Driver returns -2 after staging the buffer; the tested LCD controller wrapper still returns 0xF000000C |
| Undeclared profile read | Stops at 0x9003BD78 rather than accessing another memory range |

The fixture supplies an emulated 64×64 source buffer, initialized controller
and driver state, a synthetic event handle and mutex handle, and exact return
values at the three known SVC calls. It checks frame address, cookie, inclusive
bounds, presentation flag, stack, callee-saved registers, and the order and
arguments of the services. Unknown exceptions and memory stop execution;
there is no physical I/O. The fixture does not read the camera or use a host
simulation to replace the original instructions being checked.

## INFO connection is still open

The earlier GUI child call to `0x902BCCAC` at `0x9012B37C` is **not**
the demonstrated present queue. The next stock call at `0x9012B384`
resolves through veneer `0x90225C9C` to `0x100A8BBC` (ROM `0x91632F1C`).
That routine binds a 20-byte indexed descriptor from
`[0x103851C8+4]` and tail-dispatches event zero through `0x91632C48`.
At `0x91632CC8` an action target is indirect. Its live descriptor backing
and event behavior are not established, so this report does not infer an
ordinary INFO callback to the proven driver entry. The separate mode-9
LCD control reply and alternate GUI completion records also do not prove it.

The next narrow experiment is to recover the producer of
`[0x103851C8+4]` or an independently backed event-0 descriptor for one
known ordinary INFO selection, then trace which action produces the layer
descriptor consumed by the controller. Do not inject a fictitious descriptor
or use controller return codes to infer physical refresh. The actual wake
recipient, MMIO, first scanout, and post-power-on ordering remain unobserved.

## Reproduce

Use only the authorized C1.02 decoded B component with pinned SHA-256
`c7eb89f1a8e699fdd92c907989682d6d8746a46648436137cbd7e138f9afc3ff`.
Prerequisite: an already authorized Unicorn 2.1.4 environment; the
[separate raster build](d3300-c102-hif-raster.md) also verifies the queue.

```sh
set -o pipefail
python3 -B tools/d3300_unicorn_display_queue.py "$D3300_B_FIRMWARE" \
  | diff -u reports/verified-unicorn-display-queue.json -
python3 -B -m unittest -q tests.test_b_thumb_caption_probe
```
