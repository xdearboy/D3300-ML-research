# D3300 C1.02 B: conditional PreInit completion

The [JFBS probe](d3300-c102-info-jfbs.md) supplies a SYSC completion;
the [resume probe](d3300-c102-info-resume.md) supplies both Release state
and key 0x54. Here **none of those three are supplied**. In one bounded
profile, a display-record notification received *before* Release survives
into AppSuspend. The first controller mode is still 9. A subsequent
timer event leads to mode 1 and the ordinary INFO foreground gate.
This is not a camera boot observation.

## Which order does the code impose?

With the KRCC system port unbound, put three synthetic inputs through the
stock code. The [display-record probe](d3300-c102-info-kr-record.md) supplies
the property RAM and notification payload; replay its selector 14 in the
shared buffer. Then run the real constructors, ring puts and decoders for
two zero-filled records. At this point no message has been posted.

| Input, in insertion order | Deferred selector | Subtype, payload bytes +16/+17 | SYSC key |
|---|---:|---|---:|
| InfoDispData, 50 bytes, field 2 and byte 38 = 30 | 14 | 12, 2/0 | 0x38 |
| RiscControl type 24, 4 bytes, 0x9019F118 | 0 | 0, 3/1 | 0x2E |
| PowerInfo type 3, 15 bytes, 0x9019EC32 | 3 | 3, 1/2 | 0x46 |

The first call of 0x902415C4 binds KRCC via 0x90323B6C → 0x900FA9F0 →
0x9029BE70. The actual 20-slot walk at 0x9029BE3C posts in selector order
**0, 3, 14** (subtypes **0, 3, 12**), not insertion order. This is a post
order for already buffered records, not proof of arrival order, task
priority, or an empty buffer at cold start. The harness delivers the
captured bytes in that order. The rest of 0x902415C4 is not run.

## Six prerequisites for this completion

The system constructor selects CSYSCSysBootUpPreInitState. The six
words at offsets +36/+40/+44/+48/+52/+56 start at zero. 0x9032C0A2
requires all six nonzero on this path.

1. 0x2E → 0x9032C1C4 sets +36 and emits internal 0x20030060.
   With the modeled card result at 0x90322C9E nonzero, 0x9032C200 sets
   +44/+48 around a real 0x61A67 request carrying the SYSC reply port.
2. 0x46 → 0x9032C1F6 sets +56. 0x38 latches AppManager +944
   without starting an application. The internal 0x20030060 → 0x2B
   sets +40; 0x20030071 → 0xA3 is **not UI event 71**.
3. The real parser 0x9013C6E8 → 0x900FBE02, with state byte zero,
   posts 0x10061A67. Its key 0x2C sets +52. Now 0x9032C03C sends
   0x20030001 to JFBS and enters BootUpRelease via 0x90326168.
4. Hand that reply to the launch probe and return its emitted 0x20030003
   to the same SYSC instance. The release key 0x54 advances to Run.
   The display latch remains set, with no second 0x38. Using the resume
   harness's UI completions and supplied timer key 0xCC, the two controller
   stores are [9, 1]. A separate foreground dispatch reaches 0x901FAE8E.

**Controls.** With the modeled card output zero, the same input prefix
stops at 110001. There is no parser request or JFBS completion, and
replaying the release message out of order reaches 0x90332C76 without
a UI activation. Separately, replaying the parser request with state 2
instead of 0 produces no reply.

**Boundaries.** Three isolated memory contexts exchange checked messages
and selected ranges. Service constructors execute, but the JFBS callback
bodies and most subsystem startup are modeled or skipped. KR links,
switches, card output, parser state, task calls, queue delivery, locks,
several writes and the Release subscriber setup at 0x9031FC68 are supplied
or intercepted. See the linked probes for UI, record, timer and foreground
limits. Neither a physical record, its arrival time, a first visible frame
nor a no-lens property value is established.

```sh
python3 -B tools/d3300_unicorn_info_preinit.py "$D3300_B_FIRMWARE" | diff -u reports/verified-info-preinit.json -
python3 -B -m unittest tests.test_b_info_preinit
```
