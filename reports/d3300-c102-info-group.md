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

R6 is checked at `0x9019DE50`, before publication, not treated as
a final worker return. The 23 rejected codes copy a zero too, but
take the `0x9019CDD4` error path. This test discards those inputs;
it does not claim that the firmware itself discards them.

## Whole-group control

[The fixture](../tools/d3300_unicorn_info_group.py) starts at
`0x9016626C` on the successful-lock branch. The stock group method
at `0x903513AC` supplies the count and descriptor pointer. The loop
at `0x90169A28` calls the actual typed writers 79 times: 75 word
fields, three unsigned bytes, one signed byte. The **entire** resulting
4,008-byte property bank is compared with an independent projection
over the original bank and the group descriptors, including every
untouched byte. An all-ones canary also exercises the typed copies;
it does not represent a valid camera state.

The update operator has the stock vtable and four zero subscriber-mask
words per key (layout at `0x900FA6F0`, `0x90132A54`, `0x900FA70E`).
Optional history is inactive. The slice stops at `0x9016627E`, before
the notification flush. No OS lock, notification delivery, or UI timing
is established. The bank feeds the [priority scan](d3300-c102-info-lens-status.md)
and both reads in separate slices. The scan starts at zero and selects
34 for each of the nine non-error inputs, with keys 1358 and 1363 set
to one and a host mutex-return fixture. Neither key comes from the
group. For a denied property the test intentionally supplies
the positive row-44 candidate to row 45 as a negative control; it does
not assert that geometry row 44 would refresh in that case.

```sh
python3 -B -m unittest -v tests.test_b_info_group
```

With the authorized decoded B and optional Unicorn available, the test
checks all 32 selectors. It neither observes a real lens transition nor
establishes which snapshot is first at startup or whether it reaches
a physical LCD.
