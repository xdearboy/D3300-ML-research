# D3300 C1.02 B: the AppSuspend DLYT one-shot

In the [PreInit probe](d3300-c102-info-preinit.md) the host sends the SYSC
key 0xCC. Here it supplies **one expiration**, not a key or a SYSC message.
The stock timer code builds a different envelope from the earlier generic
0x20030080 helper. Both decode to 0xCC. The delay argument is 10; this
test neither assigns a unit nor simulates elapsed time.

1. Execute the CJFBSJafPlugin +0 slot (0x90021094) separately, using its
   success result as a check on the assumption in [Launch](d3300-c102-info-jfbs.md).
   The task handle binds CJAFFTimerMessageGenerator to two signal endpoints
   and requests task FTIMMSGG with priority 25 and stack argument 2048.
2. In the same SYSC/JAFF fixture, the [resume](d3300-c102-info-resume.md)
   path reaches 0x9032916E on entering AppSuspend. CSYSCOneShotTimer
   builds a DLYT request at 0x903333C2. Capture the callback address and
   context at alarm creation, then the handle and delay at start. This
   alone sends no message.
3. Deliver one callback at the captured entry (0x9028D362). It invokes
   the generator through the secondary vtable, takes a concrete buffer
   from a one-item pool, queues (SYSC port, 204, 0) and signals 1.
   Nothing has been forwarded yet.
4. Enter the captured task at 0x900E62A4, letting one modeled wait return
   that signal. The task drains the queue, returns the buffer to the pool
   and posts 0x10010401 with 204 at +16 before its next wait. In the SYSC
   row 0x9145EED4, decoder 0x90320AFE takes the low byte of that word.
   Delivering the actual post in Suspend reaches 0x9032948E; under the
   previous record and switch fixture the controller stores [9, 1] and
   the separate foreground dispatch reaches 0x901FAE8E.

**Negative controls.** A separate instance receives no expiration. A
second arm under an already-active status returns 0xF000000C. Zero does
not enter the consumer; signal 1 with no queued element clears the signal
without posting.

**Limits.** Alarm and task delivery, OS handles, locks, the debug-manager
return, a previously available one-buffer pool and the port send boundary
are modeled. The earlier KR records, card response, OPNO values, UI
completions and cross-context handoffs are still fixtures. This is not
a reset, scheduling proof, lens classification or first visible frame.

```sh
python3 -B tools/d3300_unicorn_info_dlyt.py "$D3300_B_FIRMWARE" | diff -u reports/verified-info-dlyt.json -
python3 -B -m unittest tests.test_b_info_dlyt
```
