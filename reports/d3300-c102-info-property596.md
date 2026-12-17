# D3300 C1.02 B: why a visible row-45 payload cannot attest a successful property read

[The INFO writer](d3300-c102-info-lens-writer.md) was previously supplied with
a warm property. The same row can emit resource 150 **even on an unsuccessful
property read**. This says nothing about whether an error actually occurs on
a camera. All addresses below name the exact decoded C1.02 B, with Thumb
function addresses given without the mode bit.

## Where the four bytes come from

1. The stock setup slice at `0x900FA630..0x900FA644` copies 4,008 bytes
   starting at `0x9146E728` to `0x103DF480` and constructs the product
   data operator at `0x103E0428` (1,009 instructions). The entire result
   of the copy, initially filled with a nonzero canary, matches the ROM.
   In particular the word at offset `0x3C` starts as **zero**.
2. The factory constructor at `0x900406A0` installs the operator pointer
   at `0x10138BF4` (14 instructions). In a **separate** slice on the
   successful-lock branch of CINFOManager, `0x901661A6..0x901661BC`,
   the operator's +4 slot leads to `0x901698F2`. Key 44 selects
   `0x9146F6D0 + 20*44 = 0x9146FA40`, type 12, count 1. The type
   handler at `0x9016A5D0` reads one word at `0x103DF4BC`.
   With the initialization result the read returns zero and status
   `0xF0000000` (80 instructions). A seeded control value 10 returns 10;
   size 3 returns `0xF0000002` and leaves the destination untouched.
   This does not execute the OS wait or prove the lock succeeds at boot.
3. On a property-cache miss the descriptor at `0x90997C44` sends **key
   44** for **property 596**. This key is unrelated to the widget row number.
   GUI setup `0x9003E96C` calls `0x90129724`, which installs the Thumb
   callback `0x90129719` at +80. The +8 method of
   `CGUICApplicationInfoImpl` (`0x90165208`) clears its local result,
   requests four bytes at `0x90165410` and returns the local word at
   `0x90165544` without testing the read status.
4. For the ordinary descriptor path (object +0x11E differs from 596),
   the stock normalizer at ROM `0x9160E01C` maps raw 0..11 to
   `0x800003F1..0x800003FC` in order. An unmapped value passes through;
   the test includes already-normalized inputs. A raw **10** from the
   getter maps to `0x800003FB`; a **cached 10** does not pass the gate.

## Precedence and negative controls

- View `0x162` exits before the property lookup. With the fixture's
  ordinary view (98), only cached `0x800003F1` or `0x800003FB` proceeds
  to the status load. For tested statuses `0x7800005C`, `0x7800005D`,
  and zero the resource is 150, 154, or none, respectively.
- Removing the **locale** callback (+100) keeps the selected resource
  but prevents text output. Removing the **property** callback (+80)
  on a cache miss instead yields raw zero and the gate still passes.
- With +80 installed, a zero manager field at +0x60 exercises the original
  not-initialized error return, not a fake success. The original code
  inserts `596 = 0x800003F1` into an empty cache entry, then emits
  the resource-150 command for a **seeded** lens-absent status.
  This single uninterrupted formatter execution takes 645 instructions
  in EN and 727 in RU. The successful-lock read above is independent.
- The 204 cases cross 17 cache states, 2 views, 3 statuses and both
  locale-callback states. The empty slot uses the failed-read fixture.
  The null property callback and Russian controls are additional checks.

```sh
python3 -B tools/d3300_unicorn_info_property596.py "$STOCK_B"
```

This proves initialization, isolated stock reads, and an alternative path
to the same **text payload**, not a cold boot. Still needed: which values
survive until the first formatter call, where the actual lens status came
from, and a continuous chain from reset through that invocation to an
accepted display submission and physical scanout. Host rendering, a
cache hit, or this fallback alone cannot establish that ordering.
