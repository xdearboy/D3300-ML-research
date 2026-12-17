# C1.02 B: graphics command slots and submission contract

The previous check stopped safely at an unknown graphics-device status
read. This separate harness models **only** one constant status input and
captures two register outputs. No device interprets the graphics words.

- The original allocator loop at `0x9161F160–0x9161F204` and three calls
  to `0x9163F5F8` allocate **three slots, each 8192 bytes / 2048 words**,
  then write the offsets at `0x103D3180`. Stock code runs unmodified in
  241 traced instructions on a seeded exact-fit three-node free list.
  Slot offsets `0x80`, `0x2080`, `0x4080` are a declared host fixture,
  not camera offsets or addresses.
- With the two original initial draw words as opaque input, the stock
  submission entry `0x916185D8 → 0x91613764` checks status register
  offset `+0x20` for busy bit 2. When the explicit fixture says ready,
  original firmware writes the chosen slot offset to `+0x50` and
  word-count-minus-one to `+0x54`. It clears pending words and advances
  the ring in both the ordinary 0→1 and wraparound 2→0 case (56
  instructions each). An empty queue never accesses the device status.
  A busy response does not write or rotate and hits the instruction cap
  in the original status poll.
- Both GPU register and command-memory aperture pointers at RAM
  `0x1013DBBC/+4` are **zero** in the verified reset-copy source at ROM
  `0x916C7B3C`. Their stock active initialization and graphics
  microarchitecture are not established by this fixture; never substitute
  the synthetic address here for a physical access. This is a different
  device boundary from the LCD driver and vertical refresh.

The code registers at `+0x50` and `+0x54` only refer to the
GPU command ring, not an LCD frame buffer. The first two staged words
set initial graphics state. They cannot draw the INFO frame by themselves.
To produce real pixels this investigation still needs surface/renderer
assignment and actual command execution (including rasterization, flush
and GPU completion), not another software-drawn mock.

## Reproduce

```sh
python3 -B tools/d3300_unicorn_info_gpu_submit.py "$D3300_B_FIRMWARE" \
  | diff -u reports/verified-info-gpu-submit.json -
```

In addition to the guarded execution, LLVM 19 and Rizin 0.9.1 independently
decoded the original allocation and submit windows read-only. Example:

```sh
rizin -NN -q -n -a arm -b 32 -E little -m 0x90020000 -e scr.color=0 \
  -c 'ahb 32 @ 0x91613764;pd 28 @ 0x91613764;ahb 32 @ 0x9161f160;pd 32 @ 0x9161f160' \
  "$D3300_B_FIRMWARE"
```
