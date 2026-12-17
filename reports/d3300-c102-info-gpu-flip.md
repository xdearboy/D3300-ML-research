# Stock INFO renderer targets reach the device command boundary

The previous metadata-only replay skipped GPU command work around the flip.
This replay removes that gap for one warm, no-depth/stencil configuration.
It couples the stock-derived INFO descriptors and the stock 2048-word slot
allocation to the original A32 flip, command writer and submit tail.

| Stock stage | Result in the guarded host replay |
| --- | --- |
| `0x9161E490 → 0x9161BDC4` | When bit 0 is set at renderer state +104, read both native target descriptors and calculate 640 pixels per row from the 2560-byte pitch and 32 bpp. The division executes original code in the independently copied kernel range. |
| `0x9161F3BC → 0x9164F424` | Original packet headers and values appear in RAM. Selectors 0/1 receive `0x2F911400`/`0x2FA62C00`; selectors 8/9 receive `0x02800004` (pitch high half; low bits are the chosen no-depth fixture format). |
| `0x9161E510`, `0x91618FA8` | Original writer queues commands with selectors `0x21` and `0x22`. Flip changes the active RAM target; independent `0x3110` query returns the prior target. |
| `0x91618FD4..DC` | With only a modeled ready status, original CPU writes slot offset `0x80` and count-minus-one 23 to the synthetic aperture at +0x50/+0x54, after changing the mask/clear words at +0x0C/+0x10. |

The two runs execute 833 and 834 original instructions. With the pending
target bit cleared, the packet shrinks from 24 to 8 words and omits the
target/pitch writes, while still flipping. In the busy control register
writes are forbidden by the harness, and execution stops bounded in the
real hardware status loop at `0x9164F754`.

The positive replay stops at `0x91618FE0`, immediately **before** completion
wait. Commands, target addresses and submit register sinks are observed;
no device identity, native MMIO mapping, interrupt completion, interpretation
of the command stream, pixel generation or actual LCD display is claimed.
The specific warm configuration and synthetic command-slot memory are not
boot observations.

The next informative experiment is to follow the original rectangle's
path/manual tessellation commands, rather than labelling these buffer
setup packets pixels. Then compare the device machine's documented command
contract against that trace; never fill the expected framebuffer in host
code and call it firmware output.

## Reproduce

Original C1.02 B only; the verified [address and result ledger](verified-info-gpu-flip.json)
contains digests, file offsets and complete expected words. No firmware is
stored in the repository. Use the previously authorized isolated Unicorn:

```sh
python3 -B tools/d3300_unicorn_info_gpu_flip.py "$D3300_B_FIRMWARE"
python3 -B -m unittest tests.test_b_thumb_caption_probe
```

Independent Rizin 0.9.1:

```sh
rizin -NN -q -n -a arm -b 32 -E little -m 0x90020000 -e scr.color=0 \
  -c 'ahb 32 @ 0x9161bdf8;pd 6 @ 0x9161bdf8;ahb 32 @ 0x91618fc4;pd 8 @ 0x91618fc4' \
  "$D3300_B_FIRMWARE"
```
