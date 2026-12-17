# D3300 C1.02 B: the OpenVG driver identifies itself as TAKUMI GV330

The stock A32 string dispatcher returns **TAKUMI Corporation / GV330 / 1.1**.
This matches [Khronos OpenVG conformance entry 51, May 9, 2010](https://www.khronos.org/conformance/adopters/conformant-products/openvg)
and [Takumi's GV330 product table, slide 3](https://www.khronos.org/assets/uploads/developers/library/2010-tokyo-press-update/Takumi-GShark_Tokyo-Dec10.pdf#page=3).
That conformance entry describes a different test system, not a certification
of the Nikon board or a source of D3300 register definitions.

## What was measured

The harness executes the original branch at ROM `0x91627540` and the
`vgGetString`-compatible leaf at `0x9161EFEC..0x9161F023` at their copied
addresses. The only mapped ranges are 60 bytes of code and four read-only
pointer slots. No stack, EGL state, device registers or returned strings are
seeded. The host resolves the actual return value via the existing verified
startup copy (`0x915C70C0 → 0x1003CD60`, length `0xE02DC`) and reads at
most 32 bytes of the SHA-locked stock input for a NUL-terminated string.

| [OpenVG 1.1 §15.3.2](https://registry.khronos.org/OpenVG/specs/openvg-1.1.pdf#page=196) | Literal ROM | Returned pointer | String ROM | Result |
|---|---|---|---|---|
| `0x2300` vendor | `9161F258` | `100DF854` | `91669BB4` | TAKUMI Corporation |
| `0x2301` renderer | `9161F25C` | `100DF47D` | `916697DD` | GV330 |
| `0x2302` version | `9161F260` | `100DF479` | `916697D9` | 1.1 |
| `0x2303` extensions | `9161F264` | `100DF478` | `916697D8` | empty string |

Each valid selector loads exactly one pointer. Both adjacent invalid values
(`0x22FF`, `0x2304`) return NULL without a data read. The empty extension
string is **not** NULL. This isolates an implementation helper: it does not
test the specification's no-current-context behavior or prove that INFO
itself ever asks for the vendor name.

## Link to the command path and remaining boundary

Static, not executed here: the neighboring hardware-query wrapper reads
the same API state anchor (`0x101273F4`) as initialization and flush.
Its two branches lead to the helpers immediately preceding the string
dispatcher. Initialization calls `0x9161F024`, adjacent to the dispatcher;
the native pbuffer flush branch runs via `0x9165A96C → 0x916235A4 →
0x9161B72C` to the state-pair writer `0x9161F48C`. This is supporting
code-layout and cross-reference evidence, not a silicon ID read.

The graphics readiness boundary at `0x9164F754` / `0xA1100020` is unchanged.
An API-level OpenVG implementation is not a decoder for the 67-word queue.
Before treating any candidate device model as compatible, check its documented
command-address/count contract (`+0x50`, `+0x54`, words minus one), readiness
bit and completion path against the native submit and IRQ routines. No GPU
execution, register response, interrupt, pixels or working LCD is claimed.

## Reproduce

Use the existing pinned ARM Unicorn 2.1.4 environment, set
`D3300_B_FIRMWARE` to the locally supplied C1.02 B component and run:

```sh
python3 -B tools/d3300_unicorn_info_gpu_identity.py "$D3300_B_FIRMWARE" | diff -u reports/verified-info-gpu-identity.json -
python3 -B -m unittest -v tests.test_b_gpu_identity
```

The [normalized record](verified-info-gpu-identity.json) includes the input
digest, observed loads, instruction counts, controls and static branch targets.
