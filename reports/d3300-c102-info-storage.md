# D3300 C1.02 B: a storage completion can unblock PreInit

The [switch probe](d3300-c102-info-opno.md) supplied both the card query
and the immediate-ready answer. Here both calls execute. In the delayed
case **the missing reply matters, not its success status**: both the
successful operation and a modeled failure allow PreInit to continue.
This is command 1, reply **0x10061601**, not the [separate command-3
reply or local UI event 71](d3300-c102-info-start-event.md).

| Input before the RISC message | ID 56 | STMA operation result | SYSC key | PreInit after internal messages → after reply | Controller modes |
|---|---:|---|---|---|---|
| no callback, property 1300 low bit clear | 0 | not queued | none | 111101 | 9, 1 |
| callback with argument 1 | 1 | withheld | none | 110001 | no request yet |
| same | 1 | 0xF0000000 | 0x71 (113) | 110001 → 111101 | 9, 1 |
| same | 1 | 0xF0000005 → 0xF0000009 | 0x73 (115) | 110001 → 111101 | 9, 1 |

1. The stock query 0x9032ECBA → 0x90241458 → COPNOProductManager
   +92 → 0x9013D71A reads cache 0x10139548. For the reset-copy sentinel
   FFFFFFFF and this call's argument 0, the receiver reads property
   1300 bit 0 (0x9013D700), not a live SD device. The optional host
   input invokes the callback referenced at 0x91478AF8. Its stock
   code changes the cache before posting switch 56, so the query can
   already observe 1 **without** delivery of the queued switch update.
2. 0x90324440 initializes the completion word to 1. Both branches
   overwrite it. With zero slots requested, 0x901FE292 clears the word;
   0x90171C1C marks slot 0, 0x90171C32 checks it and 0x901FE2E0 sets
   the completion word. With one slot, 0x901FDF7E clears the word;
   the storage information object initialized from the seven-ID group
   at 0x91458BE8 yields status 0, not 4. 0x90170500 writes **another**
   word to 1. The branch at 0x901FDFB0 leaves completion clear.
3. The second branch submits command 1 for slot 0 to the real priority
   queue at service +660. One item comes from a host-supplied pool.
   The host invokes the service's secondary +4 callback (0x9004E8CA);
   0x901295FA dequeues that item and 0x9004E3C6 dispatches command 1.
   Only the operation at 0x901FE130 is varied between these two runs.
   The captured port packet has type 0x10061601 and slot byte zero.
   Stop before 0x9004E47A; do not assume later worker cleanup or messages.
4. The host delivers this packet. 0x90320A4E selects 0x9032030C or
   0x90320340 via different keys. Both reach 0x90322CE2 → 0x90322C50
   in this profile. 0x9032C200 now sends the parser request 0x61A67.
   After its acknowledgment the six flags reach 111111. Deliver the
   captured completion to JFBS as before. The same field 2 and delivered
   switch bit 9, then one modeled alarm, give mode 9 → 1 and the gate
   0x901FAE8E in all three completed runs.

**Limits.** This is conditional control flow, not a reset or a camera
observation. Host choices include the optional SD callback and its timing,
the device and storage call results, manager and pool links, lock and task
services, event delivery, suppression of property writes and the earlier
UI and KR fixtures. The service constructor runs with two subsidiary
constructors stubbed. No card I/O, real task ordering, LCD scanout, actual
switch positions or first visible frame is established. The printed step
counts and digests are for the accumulated system-side trace, excluding
the separate JFBS and InfoDispData runs.

```sh
python3 -B tools/d3300_unicorn_info_storage.py "$D3300_B_FIRMWARE" | diff -u reports/verified-info-storage.json -
python3 -B -m unittest tests.test_b_info_storage
```
