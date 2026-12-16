# D3300 C1.02 B: where launch key 0x54 comes from

[The resume probe](d3300-c102-info-resume.md) supplies key 0x54 in the
BootUpRelease state. This separate run **does not supply the key**. Given
the launch-task entry, completed callback slots and a SYSC reply, the
stock launch loop posts message 0x20030003 with mode zero. The stock SYSC
decoder returns 0x54 for that exact message. This is not a boot trace.

## Partial order under test

1. Constructors and registration run in bounded windows, with OS calls
   returned by the harness. CJFBSTaskHandler requests priority 18.
   The common task entry at 0x9015B250 calls CJFBSTask +28 (0x900208E0);
   0x9002084A walks nine rows at 0x909151A0. A plugin result 0 stops
   the walk, 1 or 2 clears its bit, others take an error path.
2. The first PBSC request (0x00060F01) leaves mask 0x1FC. The real
   CPBSCTask +16 dispatch at 0x90028D54 visits 5 callback slots and
   returns 0x10060F01. CJFBSTask +16 at 0x90020B56 consumes it and
   issues 0x00060F02 (mask 0x1F0), for another 15 callbacks. The second
   reply starts CSYSCControlMain (mask 0x1E0). At this prefix there
   is no release message.
3. 0x90024FCA binds ports; the harness invokes 0x90241470 with supplied
   completion status rather than running PreInit. It posts 0x20030001.
   On consumption, before 0x00060F03, 0x9002122C requests the copy
   [0x915C70C0, 0x916A739C) to [0x1003CD60, 0x1011D03C).
   Its arguments and subsequent range call are checked; the copy itself
   is not performed. The last 22 slots run up to their entries, but the
   loop is still waiting (mask 0x1C0) until 0x10060F03 is delivered.
4. After that reply the remaining bits clear and 0x900208C2 passes
   **zero** to 0x900207F8. 0x90021172 sends to the bound SYSC port;
   0x900211B6 writes payload word zero. The decoder 0x903207B8 →
   0x903208C4 → 0x9024146C → 0x90323A80 reads byte +16 and looks it
   up in 0x9145F2AC. Key 0x54 is not proof of the receiver state.

The pointer table at 0x91284848 is checked against all 42 constructor
stores. Relevant zero-based slots by batch: 0 CINFOStartUp,
1 COPNOInitComStartUp, 4 CKRCCInitComStartUp; 7 COPNOStartUp,
10 CSTMAStartUp, 17 CKRCCReleaseStartUp; 29 CKRCCStartUp,
40 CGUICStartUp. These are callback *dispatches*, not assertions that
services or their hardware are functional.

## Controls and limits

* Sender called separately with mode 1 produces key 0x55; keeping
  bit 1 in the pending word prevents a send.
* SYSC status 0xF0000009 takes 0x90020C12 instead of 0x90020C28,
  but still advances to the same key under this profile. Waiting for
  a reply is not synonymous with requiring an OK status.
* Main path: 3,992 stock instructions across multiple calls. Task
  creation/start, locks, some plugin boundaries, all 42 individual
  service bodies, priority changes, allocation and queue operations
  are modeled. Serialized messages are delivered in the stated order.
  No scheduler, time, peripheral input, reset-to-task proof or visible
  frame. The SYSC PreInit completion and receiver state are separate
  obligations.

With the exact local B image and Unicorn 2.1.4:

```sh
python3 -B tools/d3300_unicorn_info_jfbs.py "$D3300_B_FIRMWARE" | diff -u reports/verified-info-jfbs.json -
python3 -B -m unittest tests.test_b_info_jfbs
```
