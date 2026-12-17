# D3300 C1.02 B: why two App words can start at zero

The [initial resume fixture](d3300-c102-info-resume.md) explicitly set
App+1004 and App+1804 to zero after running the constructors. Neither
word is initialized by those constructors. There is now an independent
reason for zero: a reset-side **request** to clear the whole service area.
The result depends on DMA completion and no subsequent overwriting. This
is not a read of either word from a powered-up camera.

## Stock request vs modeled completion

1. Execute the ARM BLX at 0x90353028, entering Thumb at 0x90020098
   before the CPU copy loop. 0x900201C4 selects a table at 0x9158A044.
   The code at 0x900200B0 builds a 112-byte command buffer in initially
   dirty memory at 0xB801FC00. The launch stores actually reference that
   buffer. MMIO here is isolated in-memory scratch, not a device.
2. Interpret only the generated subset as PL330 instructions. Follow
   both counted loops, the destination address and control changes.
   The resulting incrementing zero stores exactly match both nonempty
   table entries; the zero-length middle descriptor emits no stores.
   This interpretation uses the [QEMU PL330 model](https://github.com/qemu/qemu/blob/master/hw/dma/pl330.c#L722-L798)
   for counted loops and [DMASTZ](https://github.com/qemu/qemu/blob/master/hw/dma/pl330.c#L884-L898)
   for transfer sizes; the [Linux driver](https://github.com/torvalds/linux/blob/master/drivers/dma/pl330.c)
   also defines the command opcodes. This is an instruction-set match,
   not an identification of the silicon.

   | Start | Exclusive end | DMASTZ executions |
   |---|---|---:|
   | 0x10145F60 | 0x104DC070 | 29,379 |
   | 0x1011D040 | 0x1011D408 | 8 |

3. In a separate slice the ARM BLX at 0x903530BC reaches 0x90020214.
   With no completion bit, execute and verify the back edge to that
   poll. Supplying bit 0 at 0xA1610028 lets the original code complete
   and undo the control-bit change. The intervening CPU copy routines
   and physical DMA are not run.
4. Apply just the decoded intersection with [0x103DBBE4, 0x103DCAD0)
   **before** the six service constructors. In a dirty control both
   App words, 0x103DC3C4 and 0x103DC6E4, retain 0xA5A5A5A5. In the
   modeled-clear run both remain zero, without the two fixture writes.
   This does not imply that all application or property memory is zero;
   e.g. 0x101246E4 is outside these ranges.

The [verified reset ledger](verified-info-reset.json) has the same
76,730 system-side PCs, in the same order, as the
[post-wake run](d3300-c102-info-sysc.md). That comparison excludes
both the separate reset slices (219 setup and 19 completion instructions)
and JFBS. Other supplied inputs and boundaries of the post-wake run are
unchanged. The control flow still reaches 9 → 1 and 0x901FAE8E
conditionally; the experiment does not establish a physical first frame.

```sh
python3 -B tools/d3300_unicorn_info_reset.py "$D3300_B_FIRMWARE" | diff -u reports/verified-info-reset.json -
python3 -B -m unittest tests.test_b_info_reset
```
