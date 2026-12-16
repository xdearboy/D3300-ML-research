# D3300 C1.02 B: one conditional route from mode 9 to INFO

**What changed:** the system and UI managers can request a **second**
activation without UI event 71. The first activation writes 9 into the
controller's context. With the same message and a one-byte difference
in INFO RAM, the second writes **1 or 3**. Only 1 takes the ordinary
INFO branch in the separate foreground continuation below. This is not a
boot trace or evidence that either screen was shown.

## Repeat

Run locally with the exact stock B and Unicorn 2.1.4:

```sh
python3 -B tools/d3300_unicorn_info_resume.py "$D3300_B_FIRMWARE"
python3 -B -m unittest -q tests.test_b_info_resume
```

[Checked output](verified-info-resume.json). Steps and SHA-256 cover
the concatenated little-endian 32-bit PCs of the manager, controller
and foreground slices, including explicit key packaging. Setup, record
generation and separate serializer invocations are not counted.

## Conditional experiment

Each case starts after the [stock decoder](d3300-c102-info-kr-record.md)
has consumed a supplied 50-byte record. Inputs 2 and 0 refer to its first
byte. The resulting messages are identical. Of the 4008 bytes in the
second product RAM block, only byte +60 changes: property 44 is 1 or 0.
The experiment varies **delivery of the notification**, not the time
of the underlying RAM update. Property 724 retains its copied default 1.

| Key 0x38 delivery | Other input | Controller modes | Separate foreground stop |
|---|---|---|---|
| Initial, before UI completion | 0xCC after Suspend | 9, 1 | 0x901FAE8E |
| Suspend | no 0xCC | 9, 1 | 0x901FAE8E |
| Suspend, after 0xCC | 0xCC alone did not resume | 9, 1 | 0x901FAE8E |
| Withheld | 0xCC after Suspend | 9 only | not tested |
| Suspend | OPNO 42 returns 0 | 9 only | not tested |
| Suspend | input 0 | 9, 3 | 0x901FB44C |
| Suspend | input 0 and OPNO 25 returns 1 | 9, 1 | 0x901FAE8E |

Defaults here are input 2, OPNO 42 = 1, OPNO 25 = 0. Those are **test
values**, not inferred switch positions. OPNO queries are not INFO keys.

## What stock code does

1. Supplied 0x54 is packaged at 0x90241738. System entry 0x902416A6
   reaches BootUpRelease slot +56 (0x9032C276), sends 0x20302, enters
   SysRun at 0x9032C4BC and calls AppInitial at 0x90327A70. Its 0x20301
   carries app 0x40000002 and a pointer to a CSTBLActivateParam.
2. Pass each 32-byte stock serialization to the appropriate handler by
   hand. At 0x90024AD8, 0x20302 binds the reply port and 0x20301 leads
   to 0x20101. At 0x9003FD72 the latter goes via 0x900F466C into
   CSTBLController +56. 0x90029058 stores mode 9 at 0x1034B3CC+128.
   Stop before 0x90029066. No UI drawing or physical LCD is modeled.
3. Two **host calls** to 0x90023BD6 stand in for successful phase
   completions. The manager emits 0x20105 and then 0x20020302. Its latter
   reply (key 0x87) takes 0x90327BCA, changing Initial phase 1 to 2 and
   requesting suspend 0x20305. The UI's reply 0x10020305 (key 0x88)
   takes 0x90327BE4: phase 3, AppSuspend. At 0x903333C2 the request is
   (0xCC, 10, "DLYT"); no units, alarm delivery or priority are inferred.
4. Key 0x38 latches +944 at 0x903327B4. The Initial callback +32
   (0x90332354) returns; Suspend +32 (0x9032948E) checks immediately.
   A separately supplied key 0xCC in Suspend can run the check again.
   With +972 = 1 and OPNO 42 = 0, 0x90328416 returns no selector. With
   +944 = 0 the tested path instead exits at 0x903284A6.
5. With the gates met, 0x903284A8 selects the normal path. Its request
   code 3 at 0x90332F80 is **not** the final display mode. 0x903307DC
   reads OPNO 25 and property 44. The tested cases take 0x9032FFBC
   (mode 1) or 0x9032FF34 (mode 3). The pending pair at +668 contains
   0x20000002 and the new parameter pointer. 0x9032D512 sends 0x20306.
6. Reply 0x10020306 (key 0x89) reaches AppStarting 0x90328F7C, which
   reissues 0x20301. Both UI and controller process the new parameter.
   Enter foreground **separately** at 0x901FB3DE with the same context
   and a null view +48. The mode byte is consumed and cleared. Mode 1
   goes via 0x901FB42A to 0x901FAE8E, mode 3 to the return 0x901FB44C.

## Limits

Six constructors are executed individually in their table order. The
probe supplies BootUpRelease (+280), zeros at Sys+300 and App+1804/+1004,
the key 0x54, links and lists (no primary, one secondary), ready buffers,
OPNO results, no pending UI work and two phase steps. It resets UI
+260/+264 to 0/OK as in 0x90024AF8 after those steps. Locks, selected
setters, peripheral returns, allocation, port posting, pending inserts
and timer creation are explicit boundaries with checked callers. Internal
messages 0x20030071 and 0x20030041 are recorded but not delivered.
The test cannot say what arrives first, how the camera populates its
lists and switches, or whether this foreground invocation occurs at power-on.
