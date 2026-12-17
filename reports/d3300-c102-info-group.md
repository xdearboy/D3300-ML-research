# D3300 C1.02 B: a single synthetic INFO snapshot supplies both row-45 inputs

The [property 596](d3300-c102-info-property596.md) gate and the
[lens status](d3300-c102-info-lens-status.md) are separate, but the
stock display worker can supply both from **one** 52-byte input.
This is a set of bounded host slices, not a sensor capture.

The decoder at `0x9019CD66` reads the low five bits of the first word
at `0x9019CDAA`. These become SP+12, then `0x104B904C` in the
316-byte output. [Group descriptor](D3300_C102_info_disp_data.md) 2
at `0x914ED33C` maps that location to key 44, while descriptor 47
maps the field from snapshot +24 to key 102. For this fixture the low
two bits at +24 are 2. Byte +38 is 30: leaving it zero takes an
unrelated decoder error at `0x9019DBE0`.

| Snapshot word 0, low five bits | Key 44 | GUI property 596 | Row 45 given a no-lens candidate |
| --- | --- | --- | --- |
| 0 | 0 | `0x800003F1` | Resource 150 |
| 24 | 10 | `0x800003FB` | Resource 150 |
| 2, 4, 5, 6, 7, 22, 23 | 1, 3, 4, 5, 6, 8, 9 | Other mapped values | Suppressed |
| Remaining 23 codes | 0 | Not used in this test | Decoder error, not counted |

The isolated decoder checks R6 at `0x9019DE50`, before publication,
not as a final worker return. The 23 rejected codes copy a zero too, but
take the `0x9019CDD4` error path. This test discards those inputs;
it does not claim that the firmware itself discards them.

## From decoder to publication in one run

[The worker fixture](../tools/d3300_unicorn_info_group.py) starts at
`0x9019CD66` with a one-node ring and a blank destination. It runs the
decoder, group writer, empty notification flush and unlock without a
host handoff, stopping at `0x9019DE68` after the group call. Both R0
and R6 must be `0xF0000000`. The output from the isolated decoder is
used for comparison, **not** to seed this run.

The stock method at `0x903513AC` supplies the count and descriptor
pointer. The loop at `0x90169A28` calls the typed writers 79 times:
75 word fields, three unsigned bytes, one signed byte. The **entire**
4,008-byte property bank is compared with an independent projection
over the original bank and the descriptors, including every untouched
byte. A separate post-lock canary exercises the same copies with all
bits set. It does not represent a valid camera state.

The stock constructor at `0x900FA6F0` initializes the notification
object. Subscriber masks are zero and optional history is inactive;
`0x901329D8` runs once but does not deliver any events. The host checks
the mutex SVCs, synthetic handle 7 and timeout 1000, and returns success.
This does not test scheduling, lock contention or subscribers.

## Two readers, no manual property override

The same bank feeds two separate checks:

* The [priority scan](d3300-c102-info-lens-status.md) starts at its
  caller and stores 34 after 39 CINFO reads and five OPNO ID-56 reads
  for every non-error selector. Non-group keys 1358 and 1363 retain
  their initial zeroes.
* The formatter starts with an **empty** property slot. In one execution
  the installed callback calls CINFO, the type-12 reader reads key 44
  from that bank, and the normalizer fills the slot. The Russian
  resource-150 cases take 860 and 930 instructions for inputs 0 and
  24 respectively. A second run starting from a warm property checks
  the same decision. The [failed-read control](d3300-c102-info-property596.md)
  also emits 150, but never reaches the typed reader.

For a denied property the test intentionally supplies the positive
row-44 candidate to row 45 as a negative control; it does not assert
that geometry row 44 would refresh in that case.

```sh
python3 -B -m unittest -v tests.test_b_info_group
```

With the authorized decoded B and optional Unicorn available, the test
checks all 32 selectors. The handoffs between publication, priority
scan, status query and formatting remain synthetic. There is no
observation of a real lens transition, the first snapshot at startup,
or a physical LCD frame.
