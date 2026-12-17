# D3300 C1.02 B: the switch queue changes the INFO decision

The [DLYT trace](d3300-c102-info-dlyt.md) supplied the answers to OPNO
getters. This one executes the stock switch constructors, record parser,
queue consumer and getters. An all-zero CameraSwitchInfo record can give
**two different results** at the timer check. Posting a record is not
equivalent to processing it.

| InfoDispData field → property 44 | Set bits in first 18-byte switch record | OPNO delivery | Word 42 | Word 25 | Controller modes | Foreground stop |
|---|---|---|---|---|---|---|
| 2 → 1 | none | queued only | FFFFFFFF | FFFFFFFF | 9, 1 | 0x901FAE8E |
| 2 → 1 | none | drained | 0 | FFFFFFFF | 9 | still in Suspend |
| 2 → 1 | 9 | drained | 1 | FFFFFFFF | 9, 1 | 0x901FAE8E |
| 0 → 0 | 9 | drained | 1 | FFFFFFFF | 9, 3 | 0x901FB44C |
| 0 → 0 | 9, 22 | drained | 1 | 1 | 9, 1 | 0x901FAE8E |

Bits are zero-based in the first little-endian word. No physical switch,
lens state or power-on value is inferred. Mode 9 is a controller
configuration; the mode 1 stop is an ordinary INFO gate, not scanout.

## Stock transitions

1. Run 0x900FDCD4 and the startup routines at 0x900324B6 and
   0x90032494. The 62-entry table is read from its reset-copy source.
   Capture OPNOMAIN, priority argument 38, at registration. Enter its
   captured wrapper 0x900E62A4 with the registered context. The task
   enters 0x901517F4 and sets the product's asynchronous flag before
   waiting. The zero PowerInfo record now posts updates 53 and 57;
   drain both before [PreInit](d3300-c102-info-preinit.md) consumes its
   messages. Unreported switches are not globally replaced by zero.
2. Before delivering the JFBS release, put the switch record through
   CKRRCCameraSwitchInfo +24/+28 (0x9019A96C/0x9019A9B2). The bit 22
   transition at 0x9019AC12 optionally posts 0x20062C19 for ID 25.
   At 0x9019B1D8 the parser compares bit 9. The reset value at
   0x1013F3BC forces the first update even if the bit stayed zero.
   ID 42 and ID 58 use 0x20062C10 here; 0x20062C1A ends the batch.
   A second identical zero record in a separate control produces only
   the terminator.
3. Withhold the posted pointers, or return them in order at the real
   wait. The saved task resumes at 0x902746D4, dispatches through
   0x90151C6E, releases each buffer and waits again. The controller
   cannot yet see the queued update in the first case.
4. Deliver one modeled timer expiration as before. 0x903283C8 reads
   ID 42. The low byte is sign-extended; 0x903283F0 tests **nonzero**,
   so the constructed word FFFFFFFF passes but a delivered zero does
   not in this profile. Later 0x90330804 reads ID 25. With the other
   guard satisfied it compares the entire word to **one**, not nonzero.
   This is why 25=FFFFFFFF and 25=1 differ when property 44 is zero.

**Limits.** The host selects input bytes, task handoffs, port delivery,
one expiration and one order relative to the JFBS release. It supplies
two additional fixed buffer pools, task and lock services, callbacks
for eight switch controllers, STGC logging and the earlier card, UI and
inter-service fixtures. Stock switch queries and power switch writes
cannot be replaced by host answers here. The priority argument does not
establish when OPNOMAIN ran, nor whether another producer had updated
the same switches. No reset, clock or real first frame is simulated.

```sh
python3 -B tools/d3300_unicorn_info_opno.py "$D3300_B_FIRMWARE" | diff -u reports/verified-info-opno.json -
python3 -B -m unittest tests.test_b_info_opno
```
