# D3300 C1.02 B: what populates the no-lens warning?

**A conditional producer, not a sensor trace.** In the stock INFO path,
the selector starts at index zero and returns **34** on the tested
warm-state fixture. Property **102** equal to **2** is necessary for
that candidate, but a higher-priority warning can win. GUI input **44**
refreshes the cache and **45** uses it to select locale resource **150**.
These numbers
belong to different tables. Property **596** is a separate view gate.

The [bounded regression](../tests/test_b_info_lens_status.py) starts with
a synthetic 52-byte snapshot. One test follows the isolated candidate
through to the warning text. Another publishes the whole group and runs
the priority selector from its first instruction to return. Neither
seeds the positive case with a warning code. Use decoded B with the exact digest checked by the existing
probe, and the same optional Unicorn 2.1.4 environment:

```sh
python3 -B -m unittest -v tests.test_b_info_lens_status
```

## From the snapshot to the active row

1. The [display worker](D3300_C102_info_disp_data.md) at `0x9019CD66`
   reads the word at snapshot +24 at `0x9019D9A6`. The two low bits
   0/1/2/3 become 0/1/2/0 at SP+192 (3 takes the error branch). The
   316-byte copy from SP+4 puts that word at `0x104B9100`. Descriptor
   47 at `0x914ED558` is exactly (102, 4, that address). The positive
   fixture sets byte +38 to 30. A zero there takes `0x9019DBE0`,
   leaving R6 equal to `0xF0000009` rather than `0xF0000000` at
   `0x9019DE50`, even though the decoder still copies the fields.
   The error controls inspect that copy without assuming publication.
2. The group loop at `0x90169A48` feeds the descriptor to `0x9016976C`.
   Store `0x103E0428` is constructed at `0x900FA63C` and registered
   via `0x900406AA`. Its configuration at `0x9144B9E8` references the
   20-byte records at `0x9146F6D0`. Record 102 (`0x9146FEC8`) selects
   bank word `0x103DF5A8`, type 12, count 1. In the **reset copy**,
   the type-12 slots in `0x10138B14` and `0x10138B84` resolve to
   Thumb writer `0x9016A3AC` and reader `0x9016A5D0`. The test executes
   both, not an assumed alias between the snapshot and the property bank.
3. Starting at candidate 34 in `0x901FA7A0`, dispatch at `0x902593D0`
   reaches `0x902595C2`. The getter at `0x90259252` requests ID 102,
   size 4 through CINFOManager slot 0. Only 2 passes `0x902598C0`.
   With an empty previous selection and the tested view state, the
   success path stores 34 at INFO+252 at `0x901FAA22`. Nonmatches
   continue the scan; they do not prove an empty screen.

## Does the priority scan actually reach 34?

Yes, for this synthetic case. The [group replay](../tools/d3300_unicorn_info_group.py)
publishes **all 79** normalized fields to a fresh bank. Non-group
keys **1358** and **1363** retain their initial zeroes. This exercises
the lookup of ID 56 rather than assuming it is unnecessary.

* `0x90040728`, `0x90165CD0`, `0x900FE192` and `0x90040708` construct
  and bind the manager, handler and detect-info record in four slices.
  The reset table at `0x1012B908` points slot 56 at `0x103E4210`;
  its constructor puts `0xFFFFFFFF` at +4 and zero at +8.
* `0x90258D4C` follows `COPNOHandler` slot +16 and
  `COPNOProductManager` slot +48. The getter at `0x901512CA` copies
  the two words via `0x90275E3C`. The caller tests the first against 1.
  The record's initial value gives a false predicate, not a read error.
* Execution starts at caller `0x901FA8C6`, before its service guards.
  INFO+48 is non-null, +124 and +444 are zero, the previous selection
  is −1 and the predicate object's flags start clear. The selector at
  `0x901FA782` initializes its own index to zero. On the baseline it
  returns 34, then the caller **writes 34 to INFO+252**. The test stops
  before rendering at `0x901FAA26`; conflicting type-1 rows stop on
  their distinct dispatch branch at `0x901FA94A`.
* The host models only the mutex calls within this scan. Original
  wrappers use two synthetic handles, with timeouts 1000 and −1.
  The test checks the SVC, function IDs, argument blocks, balanced
  locks and reads. There are five ID-56 reads on the baseline and
  three on the competing cases.

In every case **property 102 is 2**; only one earlier snapshot bit changes.

| Little-endian word at +20 | Competing key | Returned row | CINFO reads |
| --- | ---: | ---: | ---: |
| 0 | none | 34 | 39 |
| bit 29 | 99 | 5 | 10 |
| bit 30 | 98 | 6 | 11 |
| bit 27 | 103 | 7 | 12 |
| bit 31 | 97 | 8 | 13 |

This shows why a test that starts at 34 alone is insufficient. It does
not identify those bits with physical faults.

## From the active row to the text

The following binding is static; the test **supplies** the resulting
warm objects. `CSTBLInfoView` installs the secondary vtable
`0x915192C4` at +32 at `0x901F9D18`. Ordinary base setup
`0x901FB006` (also child `0x901FA628`) passes this interface to
configuration +28, then packet +48 and context +48. The base callback
block receives `0x9012FA95` at +20 at `0x900EF942`; the constructor
copies it to graphics +128 and stores the context at +252
(`0x9012B110..0x9012B126`). The special context key
`0x78000396` from `0x90129500` is not the queried key.

After the property gate, input 44 calls `0x9022577C` with key
`0x7800004F` and destination `0x101246E4`. Graphics +148 calls
`0x9012FA94`; the context delegates to the +32 interface. The thunk
`0x901FCF42` restores INFO. `0x901FCA66` writes default `0x78000050`
and, for a non-sentinel index and type byte 2 at row +8, `0x901FCD04`
writes the word at row +12. The [service-copy table](verified-info-table-backing.json)
is `0x1010778C + 40 * index`. Row 34's word is backed by
`0x91692048`: `0x7800005C`. The [input 45 writer](d3300-c102-info-lens-writer.md)
returns Russian “Объектив не присоединен”. Row 38 yields 154.
Row 33 and index −1 reset a stale warning to the default. **A missing
graphics callback instead leaves the previous word untouched.**

The host supplies a synthetic ring, initialized objects, inactive
optional store history, a successful lock boundary, service-copy layout,
locale and GUI storage. Only the isolated candidate test starts at
descriptor 47 and supplies the view gate. The standalone priority controls
start after taking the group lock and stop before the flush. The joint
test in [the group report](d3300-c102-info-group.md) also exercises the
empty flush. The supplied view state, task scheduling, a physical lens
event, A-to-B transport, cold boot and the first visible LCD frame remain
outside this proof.
