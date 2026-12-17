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
| 1000, alternate run | no text | inline empty string, zero length, visibility off |

The firmware does **not** contain the custom caption. The host chooses
UTF-16LE bytes and uses selector 150 for its existing style. On expiry
the host chooses the **current** row-45 result, not a saved translation.
The [joined snapshot](d3300-c102-info-group.md) test also exercises a
formerly empty line becoming a warning. A denied property cannot request
the caption. Resource 154 preempts it immediately; the native horizontal
factor for this Russian resource is 74%, not the 75% observed for 150.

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
- Empty stock output (`0x00800000`) is **not proof** of an automatic hide.
  The host explicitly requests a zero-length replacement and invokes the
  native visibility setter with zero. No image is inferred from this.
- Actual font selection, line fit and all placement matrices are checked
  in bounded slices. The [type-5 dispatcher](d3300-c102-info-lens-draw.md)
  reaches the first glyph at `0x915CFC66` for each nonempty update. This is
  not full glyph painting, GPU completion, LCD scanout, or a startup hook.
  No stock pixels, binaries or installable output are written.
