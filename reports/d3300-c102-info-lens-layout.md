# D3300 C1.02 B: deserialize the actual INFO warning widget

Earlier [renderer proof](d3300-c102-info-lens-widget.md) handed the
stock caption to a blank type-8 widget fixture. This proof obtains
its **initial layout from the original named stock asset** before feeding
the caption, not from a manually composed warning. As before, the exact
23,854,986-byte B image with SHA-256
`c7eb89f1a8e699fdd92c907989682d6d8746a46648436137cbd7e138f9afc3ff`
stays outside Git. The asset belongs to base INFO descriptor 98, not
the separate `ScrPopUp` child.

Unmodified registration code at `0x915D298E` takes a preallocated class
callback table and, through the stock 16-byte type-8 row and its builders,
writes object size 300 and installs the deserializer at ROM
`0x915CA0DC` (runtime Thumb pointer `0x1003FD7D`). 169 instructions.
The real binary reader at `0x916431DC` installs the table backed by
`0x9166A8B0`, including the original little-endian 8-, 16-, 32-bit and
byte-array operations.

The type/name header is verified independently at `0x90B8FDEA`: type 8,
ID 158 and the name `TXT_Err_Popup`. The stock parser section after the
name reads 128 bytes starting at `0x90B8FE03` in 1,320 instructions.
Its cursor lands exactly on the next object at `0x90B8FE83`: type 6,
ID 159, `IMG_Exclamation`. No separate ROM bytes are embedded in the
harness. Installed style fields and offsets:

| Initial field (local to the serialized widget) | Warning | Independent guide control |
|---|---:|---:|
| +72 / +76, local geometry | −214 / −190 | −110 / −194 |
| +116 / +120, size pair | 416 / 40 | 420 / 40 |
| +168, first style word | 38 | 16 |

`0x915CA106`, `0x915CA112` and `0x915CA11E` call the original
deserializers for these sections. These are values before applying the
scene hierarchy/geometry formatter, **not** the on-screen coordinates
or proof of font metrics. The saved object accepts all 46 bytes of the
real Russian formatter output (resource 150) through the original
text setter, and the setter leaves geometry/style intact. Truncating
the last word produces the original reader's overflow bit; callback
success alone is not a sufficient validity check.

## Reproduce

With a separately authorized local Unicorn 2.1.4 environment:

```sh
python3 -B tools/d3300_unicorn_info_lens_layout.py /path/to/b860_102.bin \
  | diff -u reports/verified-info-lens-layout.json -
D3300_B_FIRMWARE=/path/to/b860_102.bin python3 -B -m unittest \
  tests.test_b_thumb_caption_probe
```

All code/data slices are guarded, capped at 5,500 instructions and
0.25 seconds, with no MMIO access. The identified record, preallocated
object, and helper allocation remain explicit fixture boundaries.
Full parent traversal, live status order, layout-to-pixel rendering
and physical scanout are separate gates.
