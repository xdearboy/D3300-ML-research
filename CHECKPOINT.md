# D3300 C1.02: INFO initializer and power-on path

Input is known stock component B, SHA-256 `c7eb89f1a8e699fdd92c907989682d6d8746a46648436137cbd7e138f9afc3ff`, mapped at `0x90020000`. Evidence is from offline static inspection and bounded CPU emulation. No firmware, extracted resources or firmware modification goes in this branch.

## Milestone 1: baseline table source

* **Observed:** `CJFBSServicePlugin` vtable `0x91521B00`, slot 0 `0x90021209`. If incoming service mode is neither 1 nor 2, the call at `0x9002122C` takes `dst=0x1003CD60`, `src=0x915C70C0`, `size=0xE02DC` from three independently decoded literals. Its A32 helper at `0x90274BBC` routes aligned copies to `0x90274B08`, which loads from r1 and stores to r0. This source/destination pair ends exactly where the separate reset copy of four bytes starts; neither the reset-only copy set nor a nearby different relocation offset explains the table.
* **Observed within that branch:** `0x1010778C..0x101084AC` maps to `0x91691AEC..0x9169280C`. The table has 84 rows, stride 40; INFO tests the word at +0, uses byte +8 for type, and at `0x901FA960` loads +12 as a resource ID. Later predicate writes in this table update +20; a sibling table at `0x101084AC` updates +36. They do not initialize the resource ID. The ledger contains exact ROM and file offsets.
* **Independent control:** Six IDs in the recovered layout also occur in the separate BlackBack selector: predicates 5, 9, 10, 46, 47, 83 → 278, 639, 640, 288, 289, 954. Predicate **32 differs** (INFO 641 vs BlackBack 414), so the latter is not a substitution for INFO. Nine identical ROM blocks satisfy the fingerprint; content alone cannot choose the backing block. The actual copying instruction resolves the address.
* **Open:** The caller and mode for a normal cold startup, which first foreground application and view are invoked, and final display-present synchronisation. Neither a camera runtime event nor the exact localized warning has been observed. Old audit's four reset copies alone were an incomplete initialization inventory, not evidence that the table lacked ROM backing.

```sh
python3 -B tools/d3300_info_table_evidence.py "$D3300_B_FIRMWARE"
python3 -B -m unittest -v tests.test_b_info_table_backing
```

## Milestone 2: startup service and INFO application

The map `reports/verified-info-boot-path.json` records ROM address, file offset and directly decoded branches, literals, RTTI, virtual slots and table rows. The route below is static and conditional on callbacks succeeding and the stated state/queue being current.

1. **Stock initialization invokes the copy in mode 0.** The initialized `CJFBSTask` (`0x90020C3E → 0x900207C4`, vtable `0x9154B0DC`) shares the task loop at `0x9015B250`. Its startup slot +0x1C sets all nine stage bits and enters the loop at `0x9002084A`. At `0x90020878/90`, the ROM record at `0x909151E8` selects plugin 2 and mode 0. The selector `0x90020E28[2] → 0x90020E42` returns `0x1011D578+20`, matching the constructor at `0x90020F3A`. Its slot 0 is `CJFBSServicePlugin` `0x90021208` and mode 0 takes the verified INFO table copy. Earlier records at `0x909151B8` and `0x909151D0` target the same plugin with modes 2 and 1, explicitly bypassing this copy. The loop may pause for asynchronous completion, so this is not nine consecutive synchronous calls.
2. **Boot completion has both a sender and a receiver.** Upon advancing past the nine stages (`0x900208BC..C6`), the task invokes `CJFBSSendMessagePlugin` +4 with subtype 0. `0x90021198/9C` writes `0x20030003`; the subtype goes at +16 (`0x900211B6`) and the sender uses the `CSYSCControlMain` port (`0x90021160/68`, vtable +0xC `0x90024FAA`). On the receiving side, the record at `0x9145EC94` selects `0x903208C4`, which reads that +16 byte via `0x9024146C → 0x90323A80`; `0x9145F2AC` maps 0 to `0x54`. It routes to object 1, `CSYSCSysManager`, and current state's +0x38. `BootUpPreInit` has a **no-op** there. `BootUpRelease` uses `0x9032C276`, registers the UI notification port and enters `SysRunState`. This closes the missing producer edge, not the physical switch-to-task scheduling or precise event delivery order.
3. **A conditional SysRun path selects STBL/INFO, but does not yet draw ordinary INFO.** SysRun invokes object 3 (`CSYSCAppManager`) +0x2C. With `CSYSCAppInitialState` current, `0x90327B2C → 0x9032D384` creates target 2 with `{1,9,0,0,0}`. Type record `0x9145F94C → 0x9032461C` converts this to STBL activation mode 9. Via the normal, successful UI manager sequence, `0x00020101` constructs the selector-0 `CSTBLInfoView`. Separate foreground message `0x00020105` with flag 0 calls its +0x14 slot. That slot copies and clears context +128. Mode 9 table entry at `0x901FB3F9` lands at `0x901FB400`, calls `0x902676E4`, and exits through a property setter. Modes 0/1/8 go to `0x901FB42A → 0x901FAE80` instead. Neither construction nor mode-9 dispatch establishes which frame becomes visible first.
4. **Verified alternate entries and output acceptance.** Local view event 71 reaches `CSTBLInfoView` +0xCC (`0x901FC666`) and ordinary setup. The separate message `0x10061603` can reach +0xD0 (`0x901FC672`) and reenter setup when its conditions hold; the matching producer `0x9004E170` is a command reply, so reaching it on cold start is unproven. Ordinary setup selects a predicate at `0x901FB05E`; the candidate caption is gated by view and row type before `0x901FABD2/8` reads row+12 and sends its 16-bit resource ID. At `0x901FA694/8` the display child accepts a resource payload if it returns `0xF0000000`. This is a GUI acceptance site, **not an LCD scanout**. Other setup branches can use a fixed resource and have different guards. The existing timer with literal `1000` is guarded on view mode 47; mode 9's entry resets the view field to zero. It is not evidence for the desired startup duration.

### Host-only timing contract

The host can begin the overlay on its **first accepted ordinary INFO output for the current boot**, not on the switch, startup object's construction, mode 9, or BlackBack. The small state machine in `tools/d3300_info_overlay_gate.py` leaves default output untouched; only an explicit text option can start it. It holds text until exactly acceptance time +1000 ms, ignores duplicate and stale boot events, and dismisses on replacement/power-off. This is reference behavior for a simulator adapter, not firmware changes or a claim that the hardware supports a hook.

```sh
export D3300_B_FIRMWARE=/path/to/authorized/stock/component-B
python3 -B tools/d3300_info_boot_path.py "$D3300_B_FIRMWARE" | diff -u reports/verified-info-boot-path.json -
python3 -B -m unittest -v tests.test_b_info_boot_path tests.test_b_info_table_backing
```

Independent review points: `reports/b-menu-app-return.md` traces the same CSYSC port and UI activation/foreground transport for a **different app**, not a substitute for these STBL-specific vtables and activation mode. The service-copy endpoint is independently backed by the row-content and adjacent reset transfer checks in milestone 1. No C1.01/A byte is added and no unverified cross-CPU transport is assumed.

**Next smallest gap:** trace a *specific* producer of a post-mode-9 ordinary INFO activation in the cold-start state and distinguish it from manual camera input, queue retries and message numbers in other domains. Then follow the accepted child resource through display commit only far enough to identify timing/ownership. Do not equate event 71 in the UI TBB with system event 0x47 merely because the numbers match. Milestone 4 resolves the exact “Lens not attached” resource ID; the first physical frame and its relation to power-switch timing remain open. No static result alone can demonstrate actual first visible order if multiple asynchronous producers remain possible.

## Milestone 3: mode 9 is an LCD device transaction

* **Owner:** `0x901FB412 → 0x902676E4` with arguments `(0,0,1,1)` selects display device slot 0 through `0x90267626 → 0x9012EB08 → 0x900F4640`. The same array address `0x103DCAC0` is used by the registry and by its initializer; `0x9016701E → 0x9029AD3C` constructs/gets `CDPCNLCDCtrl` (RTTI/vtable `0x91516A40`) and `0x90167024` stores it in slot 0. `0x90267746` dispatches its slot 0 with option 1 and a temporary reply interface.
* **Matching command and reply:** `0x902D43F4` constructs `0x20062A0C`. `0x902D43A6` writes the command, service word `0x6000002A` and LCD device index. TBB index 5 writes reply interface at +8 and option at +21 (`0x902D43D0`). `CDPCNTask` (`0x9154ACC8`, slot +0x10 `0x9028F948`) checks the service word and uses the same offset calculation (`0xDFF9D5F9`) to choose index 5 and `0x9028F554`. That handler reads the same device index and option bytes. For observed constructor-default state 1, *if that state is still current*, `0x9028F5FC → 0x9028F3C4` acknowledges with `0x10062A01` and success via the original request's +8. The caller tests that ID and success word in `0x90267780`. State 0 instead goes through further device control slots +0x4C/+0x5C; no screen pixels are passed in this command.
* **Limit:** This is the confirmed hardware-facing **controller transaction**, not a computation of the first physical frame or of its contents. It is not a custom text path. The path after mode 9 that first renders ordinary INFO under actual cold-start scheduling remains unproven. A separate generic view event 71 is not in the 59-entry ordinary button translation; it can still arrive through typed events. System `0x20061A00` can independently yield Sys event 0x47 and routes to AppManager, which does not establish a connection to view event 71. Treat these as separate message domains until fields and sender/receiver match.

## Milestone 4: exact warning asset, two consumer false positives

* **Observed:** Stock `CGUICText` vtable `0x9154AD70` +0xC points to `0x90165AE8`. It maps argument r2 through `0x91429318` to a localized table index, reads `offset[id]` and `offset[id+1]` (`0x90165B02..0x90165B14`), and passes the selected bytes to its text decoder. The latter uses an unsigned one-byte index or two-byte index with the first byte's top bit stripped (`0x90165964..0x9016598A`), then looks up a UTF-16 code unit at `0x90646ADE+2*index`. All 36 offset tables have 1,455 ascending offsets, bounding 1,454 complete IDs (0–1453).
* **Exact separate resources:** ID **150** is “Lens not attached” at English decoder selector 3 → table 1 (`0x90679961` payload) and “Объектив не присоединен” at Russian selector 15 → table 11 (`0x9071F8F8` payload). These selector numbers are internal to the decoded call, not menu selection codes. ID **217** is the retractable-lens instruction, not ID 150. A separate branch at `0x90091DD8` loads 217 and `0x90091DE4` calls `0x90263C4A` to write it into the text payload; a widget request at `0x90091E62` can receive that payload. The two meanings agree with the [Nikon manual p. 336](https://download.nikonimglib.com/archive2/E7vrv00ZwHJt02sHgtZ15XIHOb30/D3300RM_%28En%2903.pdf#page=356). No copied locale blob is distributed.
* **Ruled out as the early INFO footer:** `0x901F8DE2` and `0x901F8E9A` load 150 under argument 3 but are **CPLAYPlayingMovie** vtable slots +0x48/+0x50 (RTTI `0x91502B20`); both reach `0x901F856E`. `0x90061B16` loads 150, but its owner is **CMENUPhotoCusPicDelView** +0x12C (RTTI `0x915058FC`); it passes the same ID via `0x90255700 → 0x90263C4A` into a widget payload. Proximity to a display function or a literal 150 is not proof of an ordinary INFO event. The recovered 84-row INFO predicate table has **neither 150 nor 217** in the low 16 bits of +12, the verified caption field. That excludes this one table path, not the broader view or dynamically chosen captions.
* **Open:** Room for a second INFO render path, a sibling warning widget, or a computed resource. The evidence distinguishes the IDs and narrows the search; it does not establish the user-reported timing, which widget owns that footer, the first LCD-visible frame, or an A-to-B event origin. The stock-boot and first accepted ordinary-INFO host timing contracts in milestones 2–3 are unchanged.

```sh
python3 -B tools/d3300_lens_warning_evidence.py "$D3300_B_FIRMWARE" | diff -u reports/verified-lens-warning.json -
python3 -B -m unittest -v tests.test_b_lens_warning_evidence tests.test_b_info_boot_path tests.test_b_info_table_backing
```

## Milestone 5: GUI enqueue is not a first frame

The [GUI queue ledger](reports/verified-info-gui-queue.json) traces the formerly anonymous callback at `0x901FA694`.

1. Ordinary INFO setup obtains `CGUICEntry` from `0x900E8BA4`. Its +0x1C, index zero, returns an embedded `CGUICView` at entry +88 (construction stride 1728). `0x901FAFF2` saves it at INFO +48. The `CGUICView` +0x58 returns a selected member of its three `CGUICChildView` slots (stride 432, base +244) when the relevant state permits.
2. `0x901FA624` puts the resource ID at payload +0. Child +0x38 and +0x3C repackage it and queue `0x0006340B` / `0x00063415` with service word `0x60000034`. Both carry the callback subobject at command +16 and the data object at +20. The widget's `0xF0000000` reports successful posting, not completion or visible pixels.
3. `CGUICTask` uses distinct jump table branches for those exact IDs: `0x900EE322[11] → 0x900EE508 → 0x900EE696` and `0x900EE344[2] → 0x900EE516 → 0x900EE6B6`. Both retrieve the matched buffer and dispatch the child secondary interface, +0x10/+0x14. The two bodies preserve the ID and can request a surface through `0x9012B308`; its optional callback at `0x902BCCAC` reads a runtime pointer. Alternate path message `0x20063412` is a separate completion record, not proven LCD scanout.
4. **Still open:** the real post-mode-9 startup event ordering, the first LCD buffer/refresh, and when the user-reported stock no-lens footer appears. The old theoretical host overlay timer may start at a simulated output boundary. If the host models enqueue and actual screen composition as separate steps, it must start the visible 1000 ms at its own first composition, not when the fake queue accepts the payload.

```sh
python3 -B tools/d3300_info_gui_queue.py "$D3300_B_FIRMWARE" | diff -u reports/verified-info-gui-queue.json -
```

## Milestone 6: bounded original-instruction probe

[Firmware emulation feasibility and reproduction](reports/d3300-c102-emulator-feasibility.md) distinguishes original Thumb instruction execution from a UI replay or hardware emulation.

## Milestone 7: complete stock caption function call/return

Official Unicorn 2.1.4 also runs the **whole** `CGUICText` locale lookup at `0x90165AE8` and its full decoder at `0x90165904` to a normal caller return. The function itself selects the source table from its resource ID and language input, decodes text and returns stock font metadata. The first English/Russian calls execute 309/391 instructions. Both warm calls execute 94 with no decoder-loop traversal. Stack and callee-saved registers are restored. This supports a narrowly scoped text harness, not LCD-rasterization or reset bring-up. [Full-function evidence](reports/verified-unicorn-full-text.json).

## Milestone 8: stock font loader, Unicode lookup and glyph contours

The [HIF outline ledger](reports/verified-unicorn-hif-glyph.json) records the original C1.02 B execution windows, guarded results and hashes, not glyph/font bytes.

- `CGUICText` returned `0x905B8470, 0x29BCD` for both locales. The two stock metadata arrays independently bound this HIF resource: its exact length leads to the next asset at `0x905E203D`, and every stock record begins `hif\x01`. This is neither a photo-format HEIF file nor a framebuffer pointer.
- Two independent A32 font registration sites, `0x9163B760` and `0x9163C1DC`, pass data and size to `0x915CD29C`. The latter writes the pair to object +12/+16 and resolves the real loader through its selected font dispatch, not a guessed opcode. The vtable at runtime `0x100E1D84` points to the copied `0x915C74E2` header routine, which explicitly checks the bytes at `0x915C75AA/BA/CA`. The loader verifies the format and extracts table locations; the bounded Unicorn harness enters after the allocator with the same stack/register contract. For the tested font, the table locations are byte offsets 52/534/2920.
- The stock Unicode lookup `0x915C7CF6` resolves each character from the range table and segmented offsets. The simple-outline function `0x915C7D12` performs signed delta decoding and writes coordinates at `0x915C81AE` (runtime `0x1003DE4E`). The four test glyphs I/L/Ж/О produced 4/6/62/42 vertices and 1/1/1/2 contours. An independent Python parser compares every coordinate, contour end and point-type flag, not merely bounding boxes. An undeclared destination, a truncated same-page input and a one-instruction cap all reject.
- This reproduces a stock path from a known font to real outline geometry in guarded host RAM. The unmodified code ran at the relocation `0x915C70C0→0x1003CD60`, with the heap contract seeded by the host. This is not a natural device boot or a first visible LCD frame. Next is to run stock scan conversion/framebuffer composition through `0x915CC7DA → 0x915CC6D6`, or bound exactly the renderer state still needed; no physical panel scheduling is inferred.

```sh
python3 -B tools/d3300_unicorn_hif_glyph.py "$D3300_B_FIRMWARE" | diff -u reports/verified-unicorn-hif-glyph.json -
python3 -B -m unittest -v tests.test_b_thumb_caption_probe
```

## Milestone 9: verified stock raster output

The [software framebuffer check](reports/d3300-c102-hif-raster.md) runs the original HIF glyph-to-path, transform, edge scanner and type-3 compositor into a strict 64×64 host buffer. I, L and Cyrillic т match the independent reference at every pixel, including antialiased borders. The released Unicorn 2.1.4 passes the narrow staged row check, while the full scan needs the pinned upstream ROM-independent ARM Thumb memory-hook fix. No change was applied to the firmware and the full-scan guard remains active. Physical LCD refresh and natural cold-start frame ordering remain open.

## Milestone 10: stock display source-buffer submission

Unchanged `CDPCNLCDCtrl` slot +0x6C and `DispChangeSrcBuf` execute together in
Unicorn. In the guarded fixture they stage a buffer and cookie, then reach
the stock T-Kernel event veneer. That is a display-driver queue boundary,
not scanout. The earlier GUI creation callback precedes event-0 descriptor
dispatch; its relation to the proven LCD submission remains open.
[Exact path, controls and repro](reports/d3300-c102-display-queue.md).

## Milestone 11: INFO descriptor install and stock action dispatch

The startup GUI initializer carries the actual ROM descriptor registry at
`0x91253D9C` into the A32 dispatcher. The optional creation callback binds two
CGUICText scratch pointers, not a framebuffer. On the tested conditional path,
seven ordinary INFO resources share the same first active-state actions; resource
150 takes a different entry. Actual ARM instructions reach the first action in
the guarded fixture for resource 278, a separately seeded active-state event,
and resource 150. The action bodies, active-state transition and physical present
are not part of this test.
[Stock registry, controls and repro](reports/d3300-c102-info-descriptor.md).

## Milestone 12: stock GUI command reaches LCD layer method

The late composition callback and real DPCN task agree on the
`0x20062A09` command and its context pointer for a guarded LCD fixture.
The last executed point is the task's call of the LCD layer method
`0x902D442C`. A conditional call sequence below that method connects
statically to the source-buffer queue verified in milestone 10. Live
INFO layer selection, its pixels and first physical scanout remain open.
[Command handlers, controls and repro](reports/d3300-c102-info-lcd-dispatch.md).

## Milestone 13: ordinary INFO's typed GPU source

Ordinary INFO initializes GUI mode 4 for GUI index 0 and selects LCD
layer 1 with GPU draw-area type 3. The original A32 graphics helper selects
one of two opaque source fields, the original GPU state machine stores
the result, and the LCD layer accessor reads it and preserves or clears the
source-update flag. These are separate guarded stock instruction slices
on seeded data, not real GPU rendering.
[Owner, source ABI, controls and repro](reports/d3300-c102-info-gpu-source.md).

## Milestone 14: source values from the stock graphics pool

The real C1.02 size planner, address writer, device-zero pair selector
and surface metadata parser agree on the two ordinary INFO source values.
The A32 query returns both from the real attribute fields. The platform
display call is omitted without emulating its effects; neither backing
range is accessed. The actual first GPU draw and the physical screen
remain unverified.
[Pool metadata and reproducible controls](reports/d3300-c102-info-gpu-pool.md).

## Milestone 15: stock INFO rectangle reaches graphics state

Original phase-0 commands write the ordinary INFO logical geometry and
black paint. A separate warm replay of phase-1 opcode D marshals the
640×480 centered rectangle and reaches the OpenVG-shaped color-transform
state boundary; the missing-surface control never reaches it. This traces
a genuine renderer input, not rendered pixels or first physical display.
[Command streams, exact ABI and checks](reports/d3300-c102-info-background.md).

## Milestone 16: stock INFO geometry and graphics command boundary

The original background code emits a bounded five-segment vector path.
The valid path and generated settings are handed to the original draw ABI
in a separate warm fixture, which stages its first two graphics words.
An unregistered path does not write commands. A full command buffer
reaches an unmapped graphics-status poll at offset +0x20. No physical
accelerator, pixel production, or LCD frame is claimed.
[Verified geometry and GPU boundary](reports/d3300-c102-info-rectangle-path.md).

## Milestone 17: graphics submission against a deliberately modeled status

Stock code allocates three 2048-word GPU command slots, waits for the busy
bit to clear, then submits slot offset and count-minus-one and rotates.
The only modeled side effect is recording the two register inputs; the
graphics accelerator does not run. Both real aperture pointers start
zero in the reset copy, so a booted hardware mapping is not implied.
[Slot allocator, MMIO contract and controls](reports/d3300-c102-info-gpu-submit.md).

## Milestone 18: same INFO pair inside OpenVG and the source query

Stock format inheritance and native getters establish 640×480, 32 bpp
and 2560-byte pitch. The same two stock INFO pool addresses reach active
renderer state. The graphics flip updates that target, and the actual
source query reports the prior address instead. The two warm CPU spans
around GPU command emission do not prove that the GPU rendered either
buffer or that a cold camera reached this path.
[Exact stock entry points and controls](reports/d3300-c102-info-gpu-binding.md).

## Milestone 19: real target and flip words submitted to a guarded device model

The stock no-depth CPU flip emits 24 words containing the two real INFO
addresses, computed pitch, and selectors for the flip. Original code sends
the offset and count-minus-one to an explicit capture aperture. With dirty
target state cleared, only eight words are staged; the busy control never
writes registers. The stop is immediately before the completion wait,
not a claim that a GPU consumed commands.
[Command-ring words, selectors and boundaries](reports/d3300-c102-info-gpu-flip.md).

## Milestone 20: stock INFO rectangle emits four closed edge primitives

The stock generated contour is consumed by the original fill-path walker,
which installs a stock float callback and writes the four exact edge
packets to allocated command RAM. Half-width changes only X coordinates;
empty-path emits nothing. These are actual CPU-produced device inputs,
not rasterized screen pixels.
[Contour coordinates, commands and controls](reports/d3300-c102-info-gpu-contour.md).

## Milestone 21: stock accelerator aperture and completion IRQ contract

Original hardware initialization sets the GPU register base to
`0xA1100000` and prepares IRQ 159. The flip replay now submits to that
numeric register bank inside the emulator. A separate bounded replay of
the real handler acknowledges only the injected matching completion bit,
then reaches the signal for the same stock semaphore that submit waits
on. Completion is injected, not a GPU raster result.
[Initializer and IRQ evidence](reports/d3300-c102-info-gpu-irq.md).

## Milestone 22: stock GPU command ring addresses, not arbitrary offsets

The original area initializer and allocator establish the command workspace
`0x2DD00000..0x2E82ABFF` and three real slot values in a fresh-area fixture.
The original flip and isolated actual rectangle packets both reach
synthetic submit registers at the authentic slot address. This is still
CPU-produced data prior to GPU consumption.
[Actual command-pool addresses and submissions](reports/d3300-c102-info-gpu-command-pool.md).

## Milestone 23: complete glyph coverage for the stock lens-warning words

Original locale lookup returns both full captions with the same actual
HIF pointer. Unmodified original font software now rasterizes all 24
visible letters, including native quadratic outlines, into guarded host
RAM. Independent coverage and exact stock bitmap hashes are recorded.
This is per-glyph software output with a diagnostic transform, not
the actual caption layout or the camera's first INFO frame.
[Caption lookup, raster and numeric checks](reports/d3300-c102-lens-caption-raster.md).

## Milestone 24: actual base scene and warning-field name

The view setup supplies descriptor 98 before the conditional child.
Original ARM code selects its six `ScrPSD_Screen` / `Screen01` groups
through the property 512/513 table. The common scene asset contains
`GR_G_ISO` and `TXT_Err_Popup`. This corrects the scope of the child
group 0x16C proofs (its asset is `ScrPopUp`). It does not yet identify
the text writer or emulate a cold, full first frame.
[Independent scene map and warm selectors](reports/d3300-c102-info-base-scene.md).

## Milestone 25: real no-lens text formatter in the base scene

Every shipped base variant identifies the same formatter for the warning
geometry and caption. Original ARM/Thumb code transforms status
`0x7800005C` into locale resource 150 and emits exactly the EN/RU no-lens
text payload. The adjacent status emits a different text; three missing
prerequisites yield no caption. This input is warm, not a proven first
status at physical startup, and the patch includes no firmware bytes.
[Stock writer, localization and controls](reports/d3300-c102-info-lens-writer.md).

## Milestone 26: original renderer copies the warning into its text widget

The actual formatter's EN/RU bytes, rather than host-supplied text, reach
the stock type-8 setter. Unmodified ARM/Thumb instructions request
exactly bytes+1, copy every byte, terminate and record its pointer and
length in the widget. Wrong type and allocation failure reject the copy.
Widget and allocator state are fixtures; this stops before text layout.
[Renderer bridge and guards](reports/d3300-c102-info-lens-widget.md).

## Milestone 27: the real warning widget, not an empty slot, holds the text

Unmodified stock class registration yields a 300-byte type-8 text object.
Its binary deserializer reads all 128 body bytes of the named
`TXT_Err_Popup` from the original base INFO asset and lands exactly at the
next icon. The earlier Russian formatter result reaches this populated
widget with geometry unchanged. A separate stock guide parses differently;
a 4-byte short record triggers the stock reader's overflow bit.
[Asset, widget fields and reader proof](reports/d3300-c102-info-lens-layout.md).

## Milestone 28: original widget coordinates are in the lower INFO area

Unmodified group parsing derives the warning owner's 320,240 anchor
from the asset. The stock coordinate getter maps parsed local position
−214,−190 into 106,430 in this 640×480 asset, with a 416×40 box.
The warm no-lens row independently passes X=106 into its named-widget
geometry helper. A wrong parent type gives only local coordinates, and
the original setter responds to changed X and Y. No physical frame claim.
[Group tree, stock coordinate conversion and controls](reports/d3300-c102-info-lens-position.md).

## Milestone 29: parsed text widget reaches the stock HIF renderer

The original type-2 scene binding points the real widget callback at
the A32 font renderer installed by stock code. It receives the actual
EN/RU UTF-16 output, style word 38 and operation 4. Its original
character/font-selection branch keeps the exact text span and selects
the previously rasterized 170,957-byte HIF from the real locale callback.
Glyph placement and screen composition remain unresolved.
[Renderer factory, real callback ABI and HIF selection](reports/d3300-c102-info-lens-font.md).

## Milestone 30: original font descriptor receives its X/Y scale

The resumed native A32 renderer replaces parsed style word 38 with
stock locale metadata size 36 and applies per-axis factors 75%/100%.
The stock ARM/VFP arithmetic, kernel division and descriptor setter
yield exactly 27×36 engine units; changed style factors change both
outputs. This is a verified font transform, not measured pixel bounds
or a full layout. Next target: stock per-character advances.
[Locale metadata, fixed-point arithmetic and control](reports/d3300-c102-info-lens-scale.md).

## Milestone 31: actual original warning fits its real widget

The original HIF advance helper and text fit loop consume all 17 EN or
23 RU UTF-16 units inside the stock 416-pixel box. Independent byte
parsing reproduces every advance and both narrower negative controls.
Optional crops use the stock software-rasterized glyphs and original
advance/scale, but line anchoring, bottom baseline and composition are
explicitly host-side. This is not a camera screenshot or cold boot.
[Exact native fit, crop reproduction and limits](reports/d3300-c102-info-lens-line.md).

## Milestone 32: original paragraph code places every native glyph

The actual asset and locale choose a 480×40 internal render extent for
the 416×40 warning widget, left alignment and integer glyph origins.
Stock paragraph measurement reaches all 17/23 matrix placements. Each
X agrees with an independent rounding of the cumulative 16.16 advances;
forcing center changes the first X to 105/35. Optional new crops use
those actual local transforms and stock glyph alpha, with only final
composition on the host. First boot, full INFO and LCD remain open.
[Real placement and full measurement](reports/d3300-c102-info-lens-align.md).

## Milestone 33: actual warning reaches hardware-backed draw

Native B constructs the OpenVG context, paint, glyph cache/font and the
stock 480×40 render image; its guarded clear produces 59 queue words, not
pixels. Leaving hardware unmodeled makes the first stock submission
trap on 0xA1100020. A separate captured-ready fixture confirms address and
count registers without executing the queue. Unchanged native layout
selects the real U+041E HIF glyph in the type-5 OpenVG branch. It stops
at the real GPU glyph entry, not at a composited or displayed frame.
[Captured clear, original glyph call and missing device contract](reports/d3300-c102-info-lens-draw.md).
