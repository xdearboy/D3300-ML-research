# Stock no-lens text in the actual INFO base screen

The exact C1.02 B [base-scene proof](d3300-c102-info-base-scene.md)
identified `ScrPSD_Screen` and its `TXT_Err_Popup` object separately
from the modal child. The warning's original formatter is now resolved.
This is **not** the numerically identical descriptor ID from a different
GUI domain.

- All six base templates register type 28 at rows 44/45. For template
  `0x1A3` these are at `0x91268378/0x91268384`, and the parallel inputs
  at `0x91231A84/0x91231A8C` are `0x800003A1/0x800003A2`.
  The other variant addresses are in the JSON ledger.
- At `0x9165E5CC/0x9165E6CC` original code loads and invokes the
  formatter from GUI registry +84. The startup init at `0x900215CE`
  supplies `0x1011F958`; the type-28 slot is `0x1011F9B4`, backed by
  ROM `0x916A9934` and pointing at ARM `0x903D9F70`.
- The selector ending A1 takes the geometry branch at `0x903DA07C`
  into the helper at `0x901E421C`. Its PC-relative reference at
  `0x901E422C` names `TXT_Err_Popup` from `0x901E4428`. The sibling
  selector ending A2 takes the content branch. With cached status
  `0x7800005C`, `0x903DA130` selects locale resource 150; status
  `0x7800005D` instead selects 154. Eligibility uses property 596,
  whose allowed values include `0x800003F1` and `0x800003FB`.
- `0x903DA260` reaches locale veneer `0x902256EC`, interworks from
  relocated `0x9160DF10 → 0x91618EB0` through stock `0x902BCC4E`
  and GUI callback +100. The actual Thumb installer at `0x9012AEA2`
  writes `0x9012AE73` to that slot. It forwards the original
  `CGUICText+0xC` method at `0x90165AE8` with its five-argument ABI.
  The resulting pointer, byte count and resource ID are written to the
  original text payload and the command is tagged `0x03000005`.

The bounded fixture executes the **whole** selected stock formatter and
decoder, not just the conditional branch. It yields `Lens not attached`
with 454 original instructions and `Объектив не присоединен` with 536.
Independent locale decoding confirms both exact text streams and
the adjacent EN control `No "Bulb" in S mode` (resource 154).
An unknown status, an ineligible property, and an absent locale callback
all yield an empty text output with command `0x00800000`.

```sh
python3 -B tools/d3300_unicorn_info_lens_writer.py "$STOCK_B" \
  | diff -u reports/verified-info-lens-writer.json -
```

The camera property cache, lens status field, allocator result and
language selector are explicitly supplied host inputs. This does not
prove which stock producer completes them first, the screen position,
actual GPU/LCD rendering or first physical boot frame.

The [status follow-up](d3300-c102-info-lens-status.md) now connects
a synthetic display snapshot to this cache through stock property 102
and INFO candidate 34. Property 596 and boot timing remain separate.
