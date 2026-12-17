# D3300 C1.02 B: INFO child popup background command

The [base-scene follow-up](d3300-c102-info-base-scene.md) independently
identifies this group's actual template as `ScrPopUp`. The geometry and
command evidence below applies to the conditional child of INFO, not
the full ISO/shutter screen (`ScrPSD_Screen`).

## Evidence

The real resource 278 state-1 descriptor stores display group `0x16C`.
The state transition writes it to GUI object +636 (ROM `0x91632D18`).
Stock initialization, not a guessed name or text match, supplies the four
render-script tables. The independent ROM selectors map that group to:

| Phase | ROM stream | Opcodes (hex) | Guarded CPU outcome |
|---|---|---|---|
| 0 | `0x9095FDD0` | 2, 1C, 3, 5, 6, B, F0015 | Original instructions store 640×480, mode 1 and black `0xFF000000`; stop before op5. |
| 1 | `0x9095FE10` | 7, F0005, D, F0006, F000A | Interpreter selects the genuine first handler; bounded second run starts at opD with a warm fixture. |
| 2 | `0x9095FE40` | 7, C | Interpreter selects the genuine first handler. |

The phase-0 caller when the state changes is `0x91632EA4 → 0x916366B0 →
0x9163D160`. Given the active state, action 2's bounded branch at
`0x9165E820` leads to phase 1 followed by phase 2 inside `0x916366FC`;
this does not date that action relative to the physical power-on switch.

Opcode D dispatches `0x91667D24 → 0x91634388 → 0x91633404`. The stock
interworking path through `0x916224EC → 0x915E6DE6 → 0x91604000 →
0x916010FC` prepares the actual rectangle renderer at ROM `0x91600EA4`
(RAM `0x10076B44`). The guarded run gets there after 206 traced
instructions, carrying opaque black, a 640×480 rectangle and center
`(320, 240)`. The subsequent 256-instruction run reaches, but does not
execute, ROM `0x91623A20` requesting parameter `0x1170 = 0`.
Khronos defines `0x1170` as the boolean color-transform parameter in
[OpenVG 1.1](https://registry.khronos.org/OpenVG/specs/openvg-1.1.pdf#page=36).
This identifies an OpenVG-shaped command, not a particular GPU model.
With no draw attachment, the same stock path exits without giving that
command (223 traced instructions).

A separate static cross-reference resolves a later path draw at
`0x916010D0 → 0x91625FA4 → 0x91616D08` with the `VG_FILL_PATH`-shaped
argument 2. That call and its backend are **not** executed by this proof.
The 640×480 numbers are logical view geometry, not an observed LCD
resolution, pitch or pixel format. No pixel memory, display I/O, physical
boot sequence or complete INFO frame has been reproduced. The host input
uses the original phase-0 settings and a declared already-attached renderer;
it does not simulate the earlier asset/render setup commands.

## Reproduce

With the exact stock component B available locally and Unicorn 2.1.4
already configured:

```sh
python3 -B tools/d3300_unicorn_info_background.py "$D3300_B_FIRMWARE" \
  | diff -u reports/verified-info-background.json -
```

Executable windows are allowlisted and receive unchanged firmware bytes
at their verified runtime addresses. Data regions are separately checked;
unknown targets or accesses trap, and the instruction/time caps still
apply. VFP is explicitly enabled only for this fixture to represent a
warm graphics context. No executable or firmware bytes are committed.
