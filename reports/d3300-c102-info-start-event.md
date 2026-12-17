# D3300 C1.02 B: what can actually re-enter ordinary INFO after mode 9?

**No cold-start winner established.** The system 0x47 hypothesis is wrong in the
constructed initial state. The local UI event 71 is reachable from a *different*
system pair and requires prior state. The competing STMA reply is not a
success notification: both normal and outstanding-command handling can emit
it. This narrows the next experiment; it does not change the overlay clock.

## Reproduce

Use the exact decoded B identified by the ledger, with the repo's existing
Unicorn 2.1.4 binding. No device, patch, network, OS emulation or firmware
fixture is needed besides the local input.

```sh
python3 -B tools/d3300_unicorn_info_start_event.py "$D3300_B_FIRMWARE"
python3 -B -m unittest -q tests.test_b_info_start_event
```

[Checked output](verified-info-start-event.json). The opt-in second test needs
the environment variable and Unicorn. Addresses are B ROM, offsets are bytes
(decimal unless prefixed). A stop is *before* execution at that address.

## 1. Conditional path to local UI 71

* **Stock instructions:** constructor 0x90321BE4 returned after 1,681 instructions,
  starting with 0xA5-filled object memory and one external byte 0x1013F25D
  selected as 0 or 255. AppManager +632 is its initial state (+64). All seven
  constructed states bind +16 to the same info object (manager +636), and
  have matching vtable handlers +0x10C / +0x110. Info +104 and word +316
  were actually cleared by the constructor, not assumed zero by the test.
* **Injected selector, real conversion:** 0x9029BF20 with selector 10 and
  payload byte 1 or 2 builds 0x20061A00 subtype 8. Transfer this exact message
  to 0x903207B8: 0x90320844 → 0x90323B10 reads byte +16. Rows 0x9145F0B4/D0
  yield system keys 0x42/0x43. Selector 12, byte 1 gives subtype 10, key
  0x47, *not* this pair. No natural scheduling or caller is seeded as fact.
* **Real dispatch:** 0x9024165A → service 3 → 0x90321F18 selects the current
  state. On 0x42, 0x903327C2 skips when info +104 equals 2 or 3; otherwise
  attempts UI 70, then sets +316 to 1 after the modeled port return **even
  for a failure**. On 0x43, 0x903327E4 returns if +316 is zero; otherwise
  clears it *before* requesting UI 71. System 0x47 resolves to +0x118
  (0x90332802, return only, initial state). Outer context +48 = 1 suppresses
  the tested 0x42. Constructed state and latch are passed between calls.

| Supplied system key | 0x43 | 0x47 | 0x42 | 0x43 | 0x43 |
|---|---:|---:|---:|---:|---:|
| UI event emitted | none | none | 70 | 71 | none |
| Latch after return | 0 | 0 | 1 | 0 | 0 |

* **Stock transport slices:** 0x903247B8 → CUIFMJAppManagerHandle +32 packs
  0x20307; 0x90034EC0 serializes it. Host-deliver the result to 0x90024AD8.
  The reset-copy row for 0x10125448 selects CUIFMJAppManager +24 on its
  secondary interface. With empty backlog, a top app and manager +252 = 0,
  0x900244CA forwards through CUIFAJAppHandle +48 as 0x2010C. The exact
  serialized result goes to 0x9003FD72 → CSTBLController → CSTBLInfoView.
  Both sends stop at 0x90031938; only the first port return is modeled.
  Changing manager +252 to 1..8 (empty backlog, +24 null) yields OK at
  0x90024AE8 without the immediate forward. Not proof of a later retry or loss.
* **Separate view fixtures:** 70 selects 0x901FC5AA. With a fresh top INFO
  view, 71 enters +0xCC → 0x901FAE80 and passes the +48 null check
  (stop 0x901FAE8E). An existing object instead takes 0x901FAF8A and returns
  OK without setup; absent top view returns 0xF0000009. We do not assume 70
  tears down the live view first. This is not a running task queue.
* **Bounded negative:** the nearest MOVS R1,#imm in the 12 preceding bytes
  of each of 19 direct Thumb BL/B.W candidates to 0x9029BF20 is never 10.
  These are syntactic matches, not a proof of data flow or absence; indirect
  dispatch, other message builders and direct event injection remain open.

## 2. Conditional path via 0x10061603

**Static:** CSTMAProductService +20 (0x9004CA84) checks +1188 and takes a
lock before queuing command 3 at priority 1, carrying the caller's reply port.
0x9015AA64 with its secondary flag clear uses queue +660, clears request +108
and inserts via 0x901295B0. 0x901295FA examines priority slots from 0 to 15.
This is intra-queue order, not priority relative to the UI task.

* 0x9004E82A skips +108 = 1, otherwise command 3 reaches 0x9004E3C6 →
  0x9004E4E4. The result of 0x9004E088 is normalized to 0xF0000000 or
  0xF0000009. 0x9004E546 loads **0x10061602** and adds 1 at 0x9004E54E.
  The earlier literal-only match misses this normal sender at 0x9004E552.
* Command 2 → 0x9004E490 → 0x9004E334 → 0x9004E0EA processes remaining
  requests; a queued command 3 takes 0x9004E15C and replies at 0x9004E170
  with fixed 0xF0000008. It is not the unique producer.

**Executed:** enter the two reply tails with seeded status, option and port;
model a successful allocation inside 0x9015A474 and stop before sending.
Both construct the same 0x10061603, service 0x60000016. Deliver only the
16-byte header to 0x90032DFA (payload intentionally **unmapped**). With top
INFO view and +48 null, 0x90032CE2 → 0x9025ACD4 → +0xD0 0x901FC672 requests
property **724**, size 4, via CINFOManager. Supply a successful getter result:
zero reaches 0x901F9E9C, one passes the ordinary setup guard at 0x901FAE8E
for each of the three statuses. This branch does not need the reply payload;
no claim about filtering *before* this controller or a failed property read.

## Remaining discriminators

Identify a real startup caller using the STBL reply port and the value/source
of 724; alternatively prove an upstream producer for the 0x42/0x43 pair.
A second foreground call after the mode-9 field clears also remains possible.
None of this orders cross-task delivery against those alternatives, establishes
which lens warning is visible, or proves LCD composition or elapsed time.
