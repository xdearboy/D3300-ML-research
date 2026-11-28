# InfoDisp 0x005A state-route reduction

The TBB at `0x90252248` accepts fourteen values (`0..13`) but contains only
two unique route targets:

| `0x005A` values | Target | Next queried property |
| --- | --- | --- |
| `0..3` | `0x9025225A` | `0x031E` |
| `4..13` | `0x9025226A` | `0x031F` |

Both routes merge at `0x90252278`, perform the same indirect property getter,
and then apply shared boolean gating. This reduces fourteen manual traces to
two unique branches.

An independent consumer at `0x9025401A..0x90254064` selects the same pair,
merges at `0x90254056`, reads a four-byte value and accepts it only when it is
equal to `1`. The two IDs are therefore structurally consistent with boolean
gating flags. Their concrete feature names remain unknown.

The two containing functions are adjacent entries in the initialized
`kernel_data_2` image. ROM source `0x916B0420` maps to RAM `0x101264A0`:

| RAM entry | Initial function pointer | Second word |
| --- | --- | --- |
| `0x101264A0` | `0x90253FF7` | `0` |
| `0x101264A8` | `0x90252201` | `0` |

This proves common table membership with an 8-byte stride. It does not prove
the table's API, owner class or safety as an extension registry.

Automated boundary scanning expands the containing initialized table to ROM
`0x916B0228..0x916B0600` (exclusive), mapped at RAM `0x101262A8`. It contains
123 consecutive `(Thumb function pointer, zero)` records. The two functions
above are entries 63 and 64. This is strong structural evidence for adjacent
stock predicates, but the record owner and registration ABI remain unproven.

The routing and numeric IDs are proven; names for the states and properties
`0x031E/0x031F` are not. `tools/d3300_state_route_analyzer.py --verify`
reconstructs the table directly from the exact firmware image.
