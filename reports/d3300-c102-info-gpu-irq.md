# Stock INFO renderer: hardware aperture and completion interrupt contract

Earlier command tests deliberately modeled the graphics register bank at
an arbitrary host address. The stock initializer independently establishes
the actual firmware-side address, so the same submit can now be replayed at
the stock numerical address inside Unicorn.

- `0x91657718 → 0x9165AEEC` is the original initialization call. The
  first 13 instructions store the ROM literal `0xA1100000` in the driver
  at `0x1013DBBC`, zero the command-memory pointer at `0x1013DBC0`, and
  write the separate configuration register `0xA200007C`. The harness stops
  before the kernel platform call after the initial register writes.
- Setup passes IRQ **159** and `0x1013DBC4` to the original kernel
  registration boundary. The reset descriptor contains attributes 1 and
  the actual handler `0x100C54E4` (ROM `0x9164F844`). The nearby original
  semaphore creation descriptor is named `A3DSEM`. The independent
  kernel-copy ROM↔RAM delta is used for all cross-module call entries.
- When the stock selected INFO buffers are submitted at the discovered
  aperture, the retained writes include `0xA1100050 = 0x80`,
  `0xA1100054 = 23` and interrupt mask `0xA110000C = 0x01000000`.
  These are writes by original instructions to guarded emulated memory,
  not to a camera.
- Given that actual mask and a **host-injected** status bit
  `0x01000000` at `0xA1100014`, the original interrupt-handler body clears
  `0xA110000C`, acknowledges `0x01000000` at `0xA1100010` and reaches
  the semaphore signal call with count 1. The hardware-mode wait reaches
  a wait on the same configured semaphore and a -1 timeout. Zero/unrelated
  status never signals; stock mode 2 returns before waiting. The kernel IRQ
  registration, acknowledger wrapper, wait and signal themselves are
  intentionally not run.

The exact backing bytes and normalized results are in
[`verified-info-gpu-irq.json`](verified-info-gpu-irq.json). The real numeric
register bank is separate from the LCD queue. These observations narrow
the GPU device contract but do not determine GPU model, command-memory
physical translation, how a GPU independently generates the completion
bit, or any output pixels. A generic OpenVG specification does not
document this implementation's register or packet protocol.

```sh
python3 -B tools/d3300_unicorn_info_gpu_irq.py "$D3300_B_FIRMWARE"
python3 -B -m unittest tests.test_b_thumb_caption_probe
```
