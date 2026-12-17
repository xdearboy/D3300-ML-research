# D3300 C1.02 B: one INFO text widget, two updates

This is a deterministic host replay, **not** a new firmware image or a
power-on recording. It exercises the [warning widget](d3300-c102-info-lens-layout.md)
at (106, 430), 416 × 40 on the 640 × 480 INFO canvas. The owner's photo
shows the normal Russian warning in the bottom strip. The photo alone
does not identify the widget or establish when it first appears.

Run against a local, authorized B component with Unicorn 2.1.4:

```sh
python3 -B tools/d3300_unicorn_info_strip.py "$D3300_B_FIRMWARE" "DEVO / D3VO.RU"
python3 -B tools/d3300_unicorn_info_strip.py "$D3300_B_FIRMWARE" "D3VO" --restore blank
python3 -B -m unittest -v tests.test_b_info_strip
```

Time is relative to the **host-supplied** first accepted ordinary INFO
event. The CLI samples the real row-45 formatter at each simulated time.
The replay keeps one 300-byte type-8 widget (ID 158, `TXT_Err_Popup`).

| Host ms | Selected text | Native result |
| ---: | --- | --- |
| 0 | DEVO / D3VO.RU | 28 bytes, 14 placements, first OpenVG glyph D |
| 999 | same | no second write or timer extension (host policy) |
| 1000 | Объектив не присоединен | 46 fresh bytes, 23 placements, first OpenVG glyph О |
| 1000, alternate run | no text | text and backing hidden, buffer retained |

The firmware does **not** contain the custom caption. The host chooses
UTF-16LE bytes and uses selector 150 for its existing style. On expiry
the host chooses the **current** row-45 result, not a saved translation.
The [joined snapshot](d3300-c102-info-group.md) test also exercises a
formerly empty line becoming a warning. A denied property cannot request
the caption. Resource 154 preempts it immediately; the native horizontal
factor for this Russian resource is 74%, not the 75% observed for 150.

## Stock row-45 visibility

The table literal at `0x90021638` is saved in startup field +64.
`0x9003E9B6` copies it to GUI registry +48. The non-override path at
`0x91637720` selects `0x100F58B4[template]` using a host-provided view
and a one-entry list of command buffers. After the cache-setup gap,
the guarded A32 loop at `0x91637888` runs with index 45. All six
`ScrPSD_Screen` templates reference the same two action banks:

| Named object | Bank | Text slot 1 | Empty slot 12 |
| --- | --- | --- | --- |
| 2: TXT_Err_Popup (158) | `0x9111013C` | type 8, text | type 1, off |
| 1: IMG_Err_Popup_base (160) | `0x91110240` | type 1, on | type 1, off |

The actual selector `0x916375E0` maps `0x03000005` to 1 and
`0x00800000` to 12. The CLI uses the stock command on restoration.
Only the custom caption uses a host-selected text command and bytes.

The text branch stops on entry to `0x9163E84C`, with the real
type-8 target and the expected record pointer. The second bank's
'on' action is table evidence only: the positive slice does not
continue through both callbacks. The empty branch runs both
`0x9163E258` callbacks to the end of row 45. Starting visible, both
objects become hidden via `0x91620974`; the text pointer and byte
count remain unchanged. The next nonempty update requests release
of the retained buffer. The fixture supplies a warm object cache, a
minimal backing image with matching prior visibility, no optional view
callback, and a fresh action cache. No claim is made about compositing.

## Native execution vs fixtures

- The accepted-update tail of the A32 type-8 callback begins here at
  `0x9163E98C`, after the comparison and style preparation. Native code
  installs the metadata, copies into the [widget](d3300-c102-info-lens-widget.md),
  requests release of the prior buffer (`0x916304DE`), dirties the type-41
  parent and sets visibility. Only heap returns are supplied at these two
  allocator boundaries. The previous buffer is unmapped on release.
- The host links the parsed records, resets the owner dirty bit between
  submissions and selects deferred mode (scene +208). It separately calls
  `0x915CA6BE`; the original mode-2 code reaches `0x9163BCBC` with operation 1,
  the newly copied bytes and their selector. The host does not run the scheduler.
- Actual font selection, line fit and all placement matrices are checked
  in bounded slices. The [type-5 dispatcher](d3300-c102-info-lens-draw.md)
  reaches the first glyph at `0x915CFC66` for each nonempty update. This is
  not full glyph painting, GPU completion, LCD scanout, or a startup hook.
  No stock pixels, binaries or installable output are written.
