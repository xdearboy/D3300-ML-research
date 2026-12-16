# D3300 C1.02 ordinary INFO render target and flip

## Verified

Stock ordinary INFO setup creates 640×480 and format 7. The stock Thumb
table maps it to native format index 3 and 4 bytes per pixel. DrawBuffer reads
32 bpp from its ROM configuration table. The stock native pixmap
constructor's post-allocation code creates and registers a record; the A32
surface getters trace its width, height and row stride (640 pixels here).
The caller supplies the stock-derived geometry/format and a bounded RAM
allocation. This is distinct from the larger pool capacity (720×480).

The pool proof computes the two real device-0 values and runs the original
attribute parser to store them at EGL surface +88/+92. A separate OpenVG
default branch replay, 172 original A32 instructions, transfers those same
values to two native descriptors. The selected buffer has
`640×480, 2560 B/row, 32 bpp`. The decisive renderer write is
`0x9161EBC4: str r7,[r4,#80]` (copied PC `0x10094864`), which selects
`0x2F911400` or `0x2FA62C00` as the current render target.

Original flip code moves the EGL surface index to the opposite descriptor
and reaches the graphics context in 62 instructions. The final nine
original instructions update the renderer's active address at `0x9161E4E4`.
The original surface query (attribute `0x3110`) returns the *former* render
target: after A→B the returned word is A, after B→A it is B. This matches
the earlier independently checked source-publication and LCD setup locations.
It is not evidence that either source has pixels in it yet.

Three controls distinguish code behavior: detached VG leaves the descriptors
and render state empty, single buffering bypasses the flip, and a synthetic
641-pixel width aligns to 648 pixels / 2592 bytes per row. The latter proves
the computed pitch is not hard-coded by the harness. The four optional
callbacks used in this fixture have zero words in the verified reset copy;
the live callback configuration of a physically booted camera is unknown.

## Replay boundary and next experiment

The executable spans are stock ISA windows on warm host fixtures. The
test separates the swap's real state updates before and after GPU command
emission; it does not assume the omitted flush or GPU device execution
succeeded. No backing buffer is mapped or read/written, no pixel format
ordering or physical LCD/boot behavior is claimed. Continue where
the stock code reads the selected render address at `0x10128B20+80`
into a command/register, correlating the two buffers against actual emitted
words without synthesizing fake pixels.

## Reproduce

Exact authorized C1.02 B only; no firmware or filled memory dump is committed.
The individual verified entry points, offsets, checks and results are in
[`verified-info-gpu-binding.json`](verified-info-gpu-binding.json).
Use a separately available Unicorn 2.1.4:

```sh
python3 -B tools/d3300_unicorn_info_gpu_binding.py "$D3300_B_FIRMWARE"
python3 -B -m unittest tests.test_b_thumb_caption_probe
```

Independent Rizin 0.9.1 check of the two writer windows, using their raw ROM
addresses (not RAM-relocated instruction PCs):

```sh
rizin -NN -q -n -a arm -b 32 -E little -m 0x90020000 -e scr.color=0 \
  -c 'ahb 32 @ 0x9161ebbc;pd 4 @ 0x9161ebbc;ahb 32 @ 0x9161e4dc;pd 4 @ 0x9161e4dc' \
  "$D3300_B_FIRMWARE"
```
