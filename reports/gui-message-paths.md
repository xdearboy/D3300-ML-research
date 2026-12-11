# D3300 C 1.02 · Conditional GUI messages 0x63406 and 0x63404

Static analysis of decoded B, little-endian Thumb, base `0x90020000`. Addresses below omit the Thumb pointer bit. The [input and GUI report](D3300_C102_input_gui.md) covers view construction, port transport and the separate setup messages 0x63402 and 0x63416. This trace starts at a different virtual method. It establishes conditional code paths only. Actual invocation, delivery, field meanings, pixel writes and display output remain unverified.

## Two screen fields

Slot +0x1EC of the CMENUTopMenuView table at `0x9151D874` points to `0x90256442`. It checks the pointer in screen+0x28 and, if present, calls its slot +0x40 with the original R1, R2=1 and R3=0 at `0x9025645A`. Either way it calls `0x90256426` at `0x90256462`. This helper reads **screen+0x2C** and, if present, calls its slot +0x4C at `0x9025643A` with R1=R2=R3=0. The outer method preserves the first result or its default 0xF0000000.

The distinction follows from the assignments during setup.

* `0x90255FA6..0x90255FB0` uses CGUICEntry slot +0x1C with selector 0 for screen+0x28. A nonzero result leads to `0x90255CEA`.
* That routine obtains values for 0x551 and 0x550 via `0x9025C41A`. At `0x90255D3C`, a value of 1 for 0x550 selects R7=2. Otherwise 1 for 0x551 selects R7=3. If neither matches, `0x90255D46` clears screen+0x2C. With either selector, `0x90255E44..0x90255E4C` stores the result of entry slot +0x1C there.
* The table at `0x9003EE20` in `0x9003EE14` maps selectors 0/1 to entry+0x58 and 2/3 to entry+0x718. The construction sequence at `0x9003E714` uses three elements of stride 0x6C0 and constructor `0x900EEA04`. The getter requires byte view+0xC equal to 0 or 2 and calls `0x900EEA9A` to place the selector at view+0x30 via `0x9012F9D8`. The senders below reject those same two status values. Reaching a send therefore requires a subsequent status change.

## Send and dispatch

Let V denote the corresponding CGUICView, M the message and H a payload holder. Both methods use primary table `0x9154ADC8` and the port at V+0x18. The port's slot 0 must return 0xF0000000 before the slot +4 send.

| Primary slot and method | M[0] | M words starting at +0x10 | Send site |
|---|---|---|---|
| +0x40 · `0x900EEF18` | 0x63416 − 0x10 = 0x63406 | V+4, original R1, original R3 | `0x900EEFA4` |
| +0x4C · `0x900EF14C` | 0x63404 | V+4, H | `0x900EF290` |

For +0x40, primary slot +0x1C must return zero. If the word at V+0x62C is nonzero and R2 was 1, the method sets V+0x630 and saves R1/R3 at +0x634/+0x638 instead of sending immediately. For +0x4C a nonzero V+0x618 similarly leads to stores at +0x61C/+0x620. Otherwise `0x90164CCA` is asked for 0x74 bytes. Both H and its slot 0 result P must be nonzero on this sender path. H goes into M, while P receives the data.

CGUICTask `0x900EE2FC` takes the low range below 0x63410, adds 0xFFF9CC00 modulo 2³² and requires an unsigned index below 16. The TBB at `0x900EE322` targets `0x900EE326 + 2 * table[index]`. Both cases check M+0x10 itself, then call slot 0 on the interface stored there. For secondary table `0x9154AE7C`, `0x90352D7A` reads the word at (V+4)+0xC, i.e. V+0x10. A nonzero result skips the main call.

| Index | Table byte and target | Secondary call | Adjustor and body |
|---|---|---|---|
| 6 | 0xD9 → `0x900EE4D8` | +0x1C at `0x900EE532`, R1/R2 from M+0x14/+0x18 | `0x900EFD6C` → `0x900EFD4E` |
| 4 | 0xF4 → `0x900EE50E` → `0x900EE544` | +0x28 at `0x900EE562`, R1 from H slot 0 | `0x900EFE78` → `0x900EFE0C` |

Both adjustors subtract four and both bodies require zero words at V+0x610 and V+0x614 to proceed. Case 6 then calls `0x9013083E` on V+0x14. At `0x90130850` it passes the low half of the first argument, the word at V+0x34 and the second argument to `0x9012B262`. Case 4 calls H slot +0x10 and secondary slot +0x38 with R1=0 at `0x900EE56A` and `0x900EE574` even if the V+0x10 test skipped slot +0x28.

## Case 4 and the five words

For the data trace, assume H slot 0 returns the same P at receipt. At `0x900EF236`, `0x9015A21C` copies four words from (V+0x65C)+0x28 into P+0x3C. The sender separately stores the byte from V+0x694 at P+0x4C and original R1 at P+0x50. In `0x900EFE20..0x900EFE2E`, the additional condition for calling `0x9012A7B6` is

```
word(P+0x50) != 0 || (word(P+0x44) != 0 && word(P+0x48) != 0)
```

For the helper at `0x90256426`, original R1 is zero, so both latter words must be nonzero. Failure skips to `0x900EFE5C`, where the calls to `0x90129500`, `0x90130A9E` and `0x9013087A` remain reachable. On success `0x900EFE48` calls with manager from V+0x604, index i from byte V+0x30, R2=P+0x3C and R3=word(P+0x50). Afterwards `0x900EFE4C..0x900EFE58` substitutes byte P+0x4C into the local copy of V+0x2C at offset 0xC and writes the copy back via `0x9012F9D8`.

Both manager methods compute B = manager + 4 × (3i + 16i). The separate fifth input word occupies the **lowest** destination address.

| Destination | `0x9012A7B6` | `0x9012A73C` |
|---|---|---|
| B+0x6C | R3 = word(P+0x50) | first stack argument |
| B+0x70, +0x74, +0x78, +0x7C | words at P+0x3C, +0x40, +0x44, +0x48 | four words starting at R2 |
| B+0x84 | untouched by this method | low byte of R3 |

`0x9012A7B6` uses STRD then STM and returns 0xF0000000 without a nested call. `0x9012A73C` also calls `0x9012A154`, `0x901294EA` and `0x90129EFE`, then sets manager+0x1D4 to 1. Shared field layout alone cannot establish that case 4 reaches the same output operations.

## Recheck

Run `D3300_FIRMWARE=/path/to/b860_102.bin python3 tests/test_gui_message_paths.py -v` from the repository root. The standard-library tests check the decoded B SHA-256, decode selected literals and short branches, follow table entries and compare instruction bytes. They do not execute the image or sample runtime state.
