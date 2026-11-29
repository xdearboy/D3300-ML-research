# Host MVP regression and coverage

## Result

- `make test`: passed.
- C host checks: 15 test executables passed, including `test_mvp_scenario`.
- Python suite: 166 tests passed, 20 skipped because `D3300_FIRMWARE` was unavailable.
- Default simulator run: passed and produced five mock shutter events.
- Camera and firmware were not modified.

## Focused gcov run

Coverage was collected from `tests/test_mvp_scenario.c`, which exercises module
load failure/success, event delivery, payload menu opening, menu activation,
OSD rendering, and unload.

| File | Lines | Branches |
|---|---:|---:|
| `core/dml.c` | 68.89% (31/45) | 81.48% (44/54) |
| `payload/dml_payload.c` | 66.17% (88/133) | 77.78% (70/90) |
| `core/dml_menu.c` | 33.33% (69/207) | 50.72% (70/138) |
| `tests/test_mvp_scenario.c` | 100% (62/62) | 100% (38/38) |

This is scenario coverage, not whole-project coverage. Unvisited menu modes,
payload shutdown errors, and hardware-only paths are outside this scenario.

## Runtime blockers

- This is a host model; the repository has no verified camera loader or installable payload.
- Button identities remain candidate mappings, not confirmed physical controls.
- Dynamic RAM callback tables and safe OSD synchronization remain unknown.
- Firmware-dependent tests need `D3300_FIRMWARE` and were skipped.
- REA could not finish `inspect_macho`: its local provider failed at `lipo` I/O,
  then reported incomplete cleanup because process inspection returned `EPERM`.

## Ghidra binary inspection

- Ghidra 12.2 imported `build/d3300_sim` as an Apple Silicon Mach-O binary.
- Its release archive lacks Apple Silicon native tools; `./gradlew buildNatives`
  built them successfully with the installed Xcode tools.
- Ghidra decompiled `_dml_register` (`0x100000650`), `_dml_unregister`
  (`0x10000077c`), `_dml_payload_on_relay_event` (`0x1000068d8`), and
  `_dml_payload_render_osd` (`0x100006a44`).
- The decompiled flow matches the host source: module validation and lifecycle,
  relay button decoding and dispatch, then menu/info/clear OSD rendering.
- This confirms the compiled simulator's host-side flow only; it does not verify
  camera firmware hooks, button identities, or safe OSD synchronization.

No camera operation is justified by these host tests or the REA attempt.
