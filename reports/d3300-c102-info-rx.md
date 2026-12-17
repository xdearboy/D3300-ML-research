# D3300 C1.02 B: the receive queue and the PowerInfo rendezvous

A queued INFO message is **not enough** to let the SYSC startup path run.
In this four-record replay the posting of PowerInfo, not InfoDispData,
signals the semaphore `KRCCWKUP`. SYSC binds and flushes the event port
*before* it waits on that semaphore. This separates two different orders:
the KR worker consumes IDs in FIFO order, while the unbound port stores
one packet per selector and flushes in slot order.

| Host callback IDs before port bind | Captured subtypes at bind | KRCCWKUP signals | First boundary / controller modes |
|---|---|---:|---|
| 45, 24, 17 | 0, 12 | 0 | wait 0x90225F34; no UI request delivered |
| 45, 24, 3, 17 | 0, 3, 12 | 1 | service 1 callback; separate continuation 9 → 1 |
| 3, 17, 24, 45 | 0, 3, 12 | 1 | service 1 callback; separate continuation 9 → 1 |

## What actually ran

1. Enter the [PBSC slot 4](d3300-c102-info-jfbs.md) implementation
   0x900323C4. Controller construction and setup now register the
   KRCCRCVC and KRCCMSGA tasks (both priority argument 20), link the
   four record receivers and request task starts, parser before receiver.
   This is not evidence of which task runs first.
2. Run the registered receiver task through 0x9017A9DA. It constructs
   a circular list of 100 slots at controller +180, requests KRCCRSEM
   (initial 0), registers the Thumb callback at driver +4 and issues a
   TX request (1, first word 1). Stop at its semaphore wait.
3. At the registered callback 0x9017A89C supply four artificial inputs:
   InfoDispData (45, 50 bytes, field 2 and byte 38 = 30), RiscControl
   (24, four zero bytes), PowerInfo (3, fifteen zero bytes) and
   CameraSwitchInfo (17, 18 bytes with bit 9 set). The filter and
   command table at 0x91478640 select the record object's +24 method.
   The driver-side path copies the record and queues an ID, not the
   complete record. Only resume the suspended task for recorded
   KRCCRSEM signal requests. It re-looks up that ID through the same
   table, invokes +28, dispatches the post-hook and advances the reader.
4. The [79 assignments](d3300-c102-info-kr-record.md) and the system
   event now originate from the **same** RAM and the same worker.
   There is no replay of a prebuilt selector 14 or a manually written
   value for 44. The 17 and 3 callbacks also feed the
   [OPNO worker](d3300-c102-info-opno.md) via the real port buffers.
   The host drains it after each producing record. Nothing in this
   exercise identifies the external source of those input bytes.
5. At registration, 0x900FD430, 0x900FD446 and 0x900FD45E request masks
   0x32, 1 and 0x70000. The post-hook for 24 adds 0x10. The hook for 3
   at 0x900FCD30 adds 1, satisfying the second mask. 0x9013CCD2 invokes
   the registered callback → 0x900FCCC0 → 0x900FD710. The signal request
   at 0x900FD71E uses the **other** semaphore (KRCCWKUP, initial 0,
   maximum 1). It then feeds 0x10000 back into the mask manager.
6. SYSC entry 0x902415C4 binds and flushes the port. The call at
   0x902415D2 → 0x90323B92 → command 0 → 0x900FA936 asks to wait on
   KRCCWKUP. With no 3 in this set, stop at the OS boundary. In the two
   positive runs a recorded signal permits the modeled wait to succeed;
   stock code then requests deletion and reaches 0x902415E8 with
   CSYSCSysManager::+20 (0x9032614E). Stop **before** invoking it.
   Separately deliver the captured messages using the existing
   [PreInit](d3300-c102-info-preinit.md) and
   [storage](d3300-c102-info-storage.md) paths. They reach 111111,
   JFBS key 0x54 and, after a modeled expiration, 0x901FAE8E.

**Limits.** The register/stack handoffs are explicit; there is no
scheduler, boot clock, live wire, firmware upload or camera I/O. The
host supplies callback timing and payloads, static guard decisions,
task/port/lock results, the command manager's bulk setup return
(only the four relevant records are initialized), outgoing TX returns,
other service handles, four surrounding SYSC hooks and the earlier
UI/SD assumptions. A waiting request is not proof of a deadlock:
PowerInfo could arrive later. Other producers and flags are not
excluded. The two orders do not imply the order on hardware, and
controller mode 1 is not evidence of scanout or a particular warning.
Counts and PC digests cover the aggregate system-side trace, including
KR worker dispatch, not separate setup slices or the JFBS trace.

```sh
python3 -B tools/d3300_unicorn_info_rx.py "$D3300_B_FIRMWARE" | diff -u reports/verified-info-rx.json -
python3 -B -m unittest tests.test_b_info_rx
```
