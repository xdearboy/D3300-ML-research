# D3300 C1.02 B: the original lower INFO warning box

This is native coordinate evidence for the actual
[parsed `TXT_Err_Popup` widget](d3300-c102-info-lens-layout.md),
not artwork and not a scanout from a cold camera. The authorized B
image is unchanged (23,854,986 bytes; SHA-256
`c7eb89f1a8e699fdd92c907989682d6d8746a46648436137cbd7e138f9afc3ff`).
Address/file-offset provenance is in the JSON ledger.

The base INFO asset contains these consecutively nested records:

- Type 41 ID 156, `GR_Err_Popup_`, at `0x90B8FCD9`.
- Type 46 ID 157, `ST_NORMAL`, at `0x90B8FDBE`; its child-count
  word at `0x90B8FDE6` is 3. The next record is the warning text.
- Type 8 ID 158, `TXT_Err_Popup`, at `0x90B8FDEA`;
  its initial local position is −214,−190,0 and its box is 416×40.

The stock type-41 deserializer installs at `0x9162B176` and routes
through `0x9162A770` to `0x9162A5F6`. The original prefix read
(`0x9160BBEC`, 79 instructions) consumes two zero list sizes. Its
numeric section beginning at `0x9162A612` (487 more instructions)
reads original bounds (−320,−240,640,480) and stores the actual
anchor (320,240,0) through the stock setters. The anchor is not
an assumed center supplied by the host.

Original getter `0x9162029A` follows a type-46 parent to the type-41
group in mode 2. It calculates X as anchorX + localX and Y as anchorY
− localY. The actual returned asset coordinate is **(106,430,0)**.
Mode 1 and the wrong-type-parent control return only the local tuple.
The stock position setter maps (106,430) back to (−214,−190); a
synthetic (62,427) instead stores (−258,−187), proving real change.

For the other direction, the stock ARM row-44 branch at
`0x903DA00C`, starting from already-cached status `0x7800005C`,
reaches the named geometry helper `0x901E421C` with descriptor 98 and
X=106 in 25 instructions. The later stock named lookup, position
setter and individual coordinate getter are separate bounded observations,
not one continuous emulation of the entire renderer.

The exact object instances, parent pointers, and already-cached status
are explicit host boundaries. To prove a live first frame still
requires the original renderer/layout and GPU execution, not merely a
host drawing of a label at these asset coordinates.

```sh
python3 -B tools/d3300_unicorn_info_lens_position.py /path/to/b860_102.bin \
  | diff -u reports/verified-info-lens-position.json -
D3300_B_FIRMWARE=/path/to/b860_102.bin python3 -B -m unittest \
  tests.test_b_thumb_caption_probe
```
