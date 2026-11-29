# Predicate scanner boundary correction

Target: decoded D3300 C 1.02 B image, SHA-256
`c7eb89f1a8e699fdd92c907989682d6d8746a46648436137cbd7e138f9afc3ff`.

The first registry inventory used the next registry entry (capped at 256 bytes)
as a scan bound. Some registry functions have unrelated local helpers between
them and the next entry, so candidate property IDs could be attributed to the
wrong predicate. The scanner now stops before an observed helper prologue after
a return or an out-of-span tail branch.

Eight entries receive shorter structural bounds:

| Index | Start | Corrected end (exclusive) |
|---:|---:|---:|
| 0 | `0x9025315A` | `0x902531D8` |
| 6 | `0x90253330` | `0x90253370` |
| 26 | `0x90254BEC` | `0x90254C50` |
| 34 | `0x9025306C` | `0x902530A2` |
| 49 | `0x9025238E` | `0x902523B4` |
| 59 | `0x9025296E` | `0x9025299A` |
| 107 | `0x90252306` | `0x90252336` |
| 116 | `0x90252F4E` | `0x90252F9A` |

The scanner also recognizes direct calls to the structurally verified query
wrapper at `0x9025214E`, in addition to its older indirect-`BLX` heuristic. For
example registry entry 120 (`0x9025300A`) passes IDs `0x0621`, `0x0601`, and
`0x0029` directly to that wrapper. The calls and IDs are proven; the property
names and meanings are not.

After correction the inventory contains 104 entries with candidates and 77
unique candidate IDs. These remain syntactic candidates, not semantic labels.

The compact review queue now also emits direct `BL` targets and resolves targets
that are themselves registry entries. This exposes composite predicates without
copying their full disassembly. Verified examples are:

- entry 50 (`0x90253DBC`) calls registry entry 49 (`0x9025238E`);
- entry 52 (`0x90253E16`) calls entries 25 (`0x90253A72`) and 50;
- entry 104 (`0x90254948`) calls entry 110 (`0x902525EC`) and the non-registry
  helper `0x902548DE`.

These edges prove control-flow composition only, not the condition meanings.
