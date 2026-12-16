# D3300 C1.02 B: actual stock warning font scale

Starting inputs are the Russian stock formatter, parsed warning widget,
mode-2 text callback and real font selection described in
[the preceding checkpoint](d3300-c102-info-lens-font.md).
The stock B image is still 23,854,986 bytes, SHA-256
`c7eb89f1a8e699fdd92c907989682d6d8746a46648436137cbd7e138f9afc3ff`.

1. Resuming near `0x9163BE6C` consumes actual locale metadata and
   changes the parsed style word from 38 to 36.
2. `0x9163BF18..0x9163BF50` calls original A32 arithmetic at
   `0x9163BB64`. Original VFP conversion and the kernel's positive
   integer division use the actual copied executable bytes. In
   particular the branch lands at runtime `0x1003A778`, backed by
   physical ROM `0x915C4AD0` in the separate kernel copy.
3. `0x91618DA8` enters the original Thumb setter at `0x9030DD90`.
   Its +4/+8 fields equal the A32 call's two output words; the
   original setter marks +72 valid. The destination storage is host
   preallocated, and nothing is painted or presented to a display.

| Fixture | Style X/Y | Stock locale X/Y | Native signed 16.16 X/Y | Engine units |
|---|---:|---:|---:|---:|
| Russian warning | 100% / 100% | 75% / 100% | 1769472 / 2359296 | 27 / 36 |
| Changed style only | 80% / 125% | 75% / 100% | 1415577 / 2949120 | 21.599991 / 45 |

Both consume 568 original instructions in the selected slices. An
independent integer calculation reproduces the per-axis truncated
intermediate divisions. These are renderer units, not observed
glyph advances, pixels, baseline placement or camera LCD timing.

```sh
python3 -B tools/d3300_unicorn_info_lens_scale.py /path/to/b860_102.bin \
  | diff -u reports/verified-info-lens-scale.json -
```
