# D3300 C1.02 B: modeled receiver registers to the ordinary INFO gate

The [earlier RX probe](d3300-c102-info-rx.md) entered the registered
callback with a supplied ID, pointer and length. This one does **not**
invoke that callback. It supplies words in a private receive aperture.
Stock IRQ code extracts the bytes; KRMAIN handles the exchange and
decides whether to call the registered receiver. The inputs remain
synthetic, not readings from A or a powered camera.

## One run, including a rejected exchange

| Supplied RX | Bytes per IRQ (header, body, final byte) | At 0x901611C8 |
|---|---|---|
| 45, comparison differs | 2, 50, 1 | skipped |
| 45, same body, comparison agrees | 2, 50, 1 | InfoDispData |
| 24 | 2, 4, 1 | RiscControl |
| 3 | 2, 15, 1 | PowerInfo |
| 17 | 2, 18, 1 | CameraSwitchInfo |

- 0x90161760 prepares the KRMAIN task at 0x901616DE and a **30-slot**
  ring with 596-byte entries, distinct from the later 100-slot KRCC
  ring. The reset-copy record 0x903531E0 supplies the A32 driver code.
  The registration call for interrupt 174 points at 0x1003B728;
  a separate GPIO registration names 0x90160EEA for (13, 7).
- With high then low pin samples the original handler posts masks 2,
  64 then 8, 64. KRMAIN starts once. Its waits and data-ready checks
  use modeled kernel and GPIO replies. After the first header setup
  each successive header is prepared inside the preceding dispatch
  tail; the sixth is merely armed, not delivered.
- Each of the 15 modeled completions reaches 0x1003B728, the original
  byte-copy loop, and 0x90161104 requesting flag 4. The status bit,
  channel words, comparison input and final byte are supplied by the
  harness. Across the exchanges there are 152 byte writes, matching the
  sum of the 15 lengths. Nonzero high bits on received words do not
  enter the destination bytes.
- For the first 45, the original comparison result leads to 0x90161514
  substituting 0xFF. 0x901611B0 skips dispatch. Both driver cursors
  advance, but there is no KRCC wake or ring entry. The second 45 with
  the same body takes the function pointer at driver +4. No inference
  about a checksum algorithm or actual line errors is needed.
- The two CPU slices share the actual ring bytes and context. Registers
  and the task stack carry across 0x90161186 and 0x901611E8. Four
  accepted entries feed the [post-wake replay](d3300-c102-info-sysc.md):
  JFBS key 0x54, controller 9 → 1 and the separate foreground gate
  at 0x901FAE8E. [Ledger](verified-info-krmain.json) counts 12,832
  PCs in the driver slice and 76,875 in the system side including the
  callback gate; JFBS is separate.

## What is not reproduced

These are reset-copy mappings and handoffs between bounded slices, not
continuous boot. IRQ registration stops at the OS boundary. Board setup
between registration and the final GPIO setup continuation, channel 1,
real interrupt timing, physical pin transitions, kernel scheduling,
the initial request to arm the first empty header, and the remote sender
are not emulated. The tested transmit slot is empty; outbound KRCC
commands are still separate boundaries. The order of the supplied
records, returned comparison values, waits and the UI handoffs remain
part of the fixture. No link to a real camera, first visible frame or
boot duration follows. For static aliases see [the transport report](b-kr-transport.md).

```sh
python3 -B tools/d3300_unicorn_info_krmain.py "$D3300_B_FIRMWARE" | diff -u reports/verified-info-krmain.json -
python3 -B -m unittest tests.test_b_info_krmain
```
