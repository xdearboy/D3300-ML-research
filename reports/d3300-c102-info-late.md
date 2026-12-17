# D3300 C1.02 B: three different waits before ordinary INFO

With the same inputs as [the post-wake run](d3300-c102-info-sysc.md),
delay **one** record until after the port binds. Keep the order of the
other records. These are not three ways of setting one ready bit.

| Delayed KR ID | Last checkpoint before the late callback | After the late delivery |
|---|---|---|
| 3, PowerInfo | Already posted subtypes 0 and 12, property 44 = 1. No KRCCWKUP signal, no SYSC delivery, flags 000000, latch 0. | One wake. The stopped SYSC frame continues through registration. The port order starts 0, 12, 3. |
| 24, RiscControl | One wake. SYSC already consumed 3, 12 and WMA. Flags 000001, latch 1; no parser request, JFBS completion or UI start. | Subtype 0 supplies the missing branch. The Risc notice and parser ack complete PreInit. |
| 45, InfoDispData | Flags 111111, JFBS release. Mode 9 is requested; the one DLYT event reaches Suspend with latch 0 and property 44 = 0. | RX writes 44 = 1 and queues subtype 12, **still** latch 0. Dispatch then sets latch 1 and requests mode 1, without another timer. |

All three paths reach the same separate foreground continuation at
0x901FAE8E. They differ in *when* the supplied record matters. For
instance, the last case rules out requiring InfoDispData for PreInit
in this profile, and a property write alone is not the second UI request.

## Boundaries

- The callback writes the existing ring. The RX worker uses the already
  bound path through 0x9029C146 and 0x9017AB10, not a second bind or a
  host-created notification. The port ledger represents KR notifications
  by **subtype** and other messages by their **message ID**.
- For delayed PowerInfo, keep the blocked SYSC registers and its stack,
  not a frozen copy of the other task's globals. Check the signal against
  the saved wait arguments and resume at 0x90168B3E with a modeled OS
  success. For delayed InfoDispData the same application and controller
  remain in memory through expiration, RX and dispatch.
- The harness chooses the callbacks, synthetic record bodies (including
  switch bit 9 and InfoDispData field 2), task turns, successful OS waits,
  timer expiration and handoffs. Other limits of the preceding run still
  apply. This does not recover physical sender order, show a cold boot,
  measure time, or establish a first visible frame.
- [Ledger](verified-info-late.json): PC hashes and counts cover the system
  side, not JFBS. The test rejects any nonmatching B image before running.

```sh
python3 -B tools/d3300_unicorn_info_late.py "$D3300_B_FIRMWARE" | diff -u reports/verified-info-late.json -
python3 -B -m unittest tests.test_b_info_late
```
