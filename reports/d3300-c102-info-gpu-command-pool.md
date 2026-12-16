# Original GPU command workspace and actual INFO submission addresses

The arbitrary offset in the earlier command-capacity test is no longer
needed in this replay. Twelve stock mixed Thumb/A32 instructions follow
`0x901692CE → 0x9029EA32 → 0x90225AAC → 0x9164FCCC` and register the
actual driver workspace start `0x2DD00000`. The original lazy allocator
initializes the reserved `0xB2AC00`-byte extent to `0x2E82ABFF`, just
before the separately verified display buffer pool at `0x2E82AC00`.

In 383 original instructions the stock graphics allocator calls the
stock Thumb heap four times for management nodes, and puts the three
8 KiB command slots at `0x2DD00000`, `0x2DD02000`, and
`0x2DD04000` in this fresh-arena fixture. The remainder begins at
`0x2DD06000`. A cold zero workspace _without the stock initializer_
fails before any allocation. The explicit host CPU metadata heap is not
the physical command arena.

Stock hardware initialization sets the command writer's base-addend to
zero, so both stock write and submission call sites use the numerical
slot addresses directly. On the exact derived first slot and a modeled
ready status, the authentic flip replay writes its 24-word buffer at
`0x2DD00000` and submits that address with 23 (count minus one) into
the stock numerical register bank `0xA1100050/54`. A separate isolated
replay compiles the real INFO rectangle's four edge packets in the same
stock address range, passes those 22 words to the original fill submit
entry, and observes `0x2DD00000` / 21 and stock rotation to the next slot.
The rectangle packets are a deliberately isolated subset, not a claim the
full render sequence or any real GPU accepted them.

No backing display buffers are mapped. The fixture does not determine
how the device consumes the stream or produces pixels, nor does it prove
initialization ordering on a physical camera. It makes those claims
testable later without assuming a ring offset or poll address.

Raw addresses, offsets and expected outputs are in
[`verified-info-gpu-command-pool.json`](verified-info-gpu-command-pool.json).

```sh
python3 -B tools/d3300_unicorn_info_gpu_command_pool.py "$D3300_B_FIRMWARE"
python3 -B -m unittest tests.test_b_thumb_caption_probe
```
