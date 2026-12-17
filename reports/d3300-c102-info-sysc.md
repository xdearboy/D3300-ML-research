# D3300 C1.02 B: the subscriber phase changes the notice order

**Correction to the shorter replay.** In the [receive-worker run](d3300-c102-info-rx.md)
we previously stopped the SYSC entry just before its first service callback
and delivered the three queued packets separately. Continuing that exact
frame changes **who posts 0x20030071**. It is the Device manager's WMA
controller, before dispatch of any of those packets. The PowerInfo handler
still supplies a necessary flag in this run but does **not** send another
copy of that notice. 0x20030071 decodes as system key 0xA3, not decimal
UI event 71. This is not a finding that either event requests INFO.

| Stage | Observed in this slice |
|---|---|
| Wake and bind | KR IDs 45, 24, 3, 17 already received. Deferred subtypes 0, 3, 12 posted; KRCCWKUP wait satisfied. |
| Resume at 0x902415E8 | Manager order Sys (+20, +24), Device (direct), Error, Mode, LiveView, App. The WMA transition issues 0x20030071. |
| Dispatch 0, 3, 12 | RiscControl issues 0x20030060, followed by 0x61A67 to the KR parser. PowerInfo sets PreInit +56. InfoDispData latches App +944. |
| Deliver the two notices in post order | PreInit flags reach 111101. The parser reply 0x10061A67 then yields 111111 and a JFBS completion. |
| Release | Device's second-stage setup runs. The separate JFBS continuation issues key 0x54. Under the earlier UI handoffs and modeled expiration the result is still 9 → 1, reaching 0x901FAE8E. |

## Checks in the original instructions

- SYSC resumes with the stopped R0–R14 and stack. The next instruction
  is an unconditional BLX; no conditional flags are imported. All six
  subscriber arrays start empty. 0x903257AE executes 17 times, with 17
  distinct slot writes at 0x903257E6. In service ID order 1–6, the row
  counts are 2, 3, 3, 4, 2, 3. The harness checks every pointer as well
  as unused slots. CJAPFChangeMode is linked to App +32.
- Device +228 is a CSYSCWMAController. 0x90326FFC writes mask 0x38D0;
  0x90326DBE selects 1 from state 0 and 0x90326F62 stores it at +56.
  0x90326FE6 calls 0x90320026, which posts the 32-byte notice through
  the normal port wrapper. Later 0x9032C1FC sets the distinct **PreInit**
  +56. Power processing revisits 0x90326F9E and exits at 0x90326FFA
  with no further notice. Property 1365 write is an explicit boundary.
- Device +16 callback fanout on RiscControl now visits all four
  subscribers. The first two return immediately; the other two enter
  the LiveView and App handlers. No host writes into the subscriber
  arrays or substitutes a successful dispatch for those four calls.
- The formerly external Device hook 0x9031FC68 now registers Device +52
  in the first STMA slot at 0x9004D748. It reads the nine property IDs
  from 0x9145FEF0 and performs three lookups at 0x9032665C and six more
  at 0x90324F2C. The [ledger](verified-info-sysc.json) gives each value.

## Can the INFO gate tell us which record came first?

[The order test](../tests/test_b_info_prebind.py) queues one fixed record each for IDs
45, 24, 3 and 17 at the registered B callback before draining the receiver.
All 24 permutations produced distinct PC prefixes. Swapping the relative order
of IDs 3 and 17 also swapped the nonzero OPNO update groups (53, 57) and (42, 58).

The SYSC packets captured at the PreInit checkpoint were byte-identical,
starting with deferred subtypes 0, 3, 12. From SYSC entry `0x902415C4` onward,
all 46,233 recorded system-side PCs matched, including the foreground continuation.
Each run had one KRCCWKUP signal, JFBS key `0x54`, and modes 9 → 1. JFBS itself
is outside that PC comparison.

The result holds for these fixed payloads, with all four records arriving
before the bind under the modeled schedule. It does not cover
[late arrivals](d3300-c102-info-late.md), establish the camera's boot order,
or show the [no-lens warning](d3300-c102-info-lens-writer.md) on the LCD.

With the local B image and Unicorn [configured as in the README](../README.md),
run from the repository root and check that the test was not skipped:

```sh
D3300_VERIFY_KR_ORDERS=1 python3 -B tests/test_b_info_prebind.py -v
```

## Scope

The supplied KR records, task ordering and explicit message delivery
still matter. The four SYSC port hooks around the wake, manager-level
property subscriptions at 0x90166408, the device callback at 0x902414DA,
several property writes, driver replies and OS operations are bounded
external calls, not live integrations. The UI assumptions from
[the resume run](d3300-c102-info-resume.md) still apply. The 76,730
traced instructions in the original 45, 24, 3, 17 run include system-side setup and replay, not the
separate JFBS execution. Neither natural ordering, physical screen
visibility, sensor state nor elapsed time follows from this run.

```sh
python3 -B tools/d3300_unicorn_info_sysc.py "$D3300_B_FIRMWARE" | diff -u reports/verified-info-sysc.json -
python3 -B -m unittest tests.test_b_info_sysc
```
