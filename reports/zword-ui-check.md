# Zword cross-check for the C 1.02 B image

Input SHA-256 `c7eb89f1a8e699fdd92c907989682d6d8746a46648436137cbd7e138f9afc3ff`.
Tested with the [Zword 0.2.1 Linux x86-64 CLI](https://github.com/sai2fast/zword/releases/tag/v0.2.1)
(build `f1623bdaf8a3`, release archive SHA-256
`fefcf9c1bea372ee709592d7583406be394d2096892c76059805681b3d164fec`).
The CLI operates locally on an analysis ELF. No firmware or Zword store
belongs in Git.

## Repeat the check

```sh
export D3300_FIRMWARE=/path/to/b860_102.bin
export D3300_ZWORD=/path/to/zword
python3 -m unittest -v tests.test_ui_elf
```

The test builds a temporary ELF and checks the graph bytes against the original
B image at each instruction address. It compares direct call targets for
relay, menu and GUI methods and checks six TBB sites. Each graph has a limit
of 300 instructions and 80 blocks. For manual inspection in a local directory
outside the checkout, choose a fresh output filename.

```sh
python3 tools/d3300_elf.py "$D3300_FIRMWARE" --ui-symbols -o /path/to/nikon-ui.elf
"$D3300_ZWORD" analyze /path/to/nikon-ui.elf --address 0x900271a4 --max-instructions 300 --max-blocks 80 --store /path/to/local-store
```

The unlabelled ELF produced the diagnostic `has no verified ARM32 code mode`
at the relay entry. The optional exporter adds 45 local ELF function symbols,
using bit 0 to indicate Thumb. The names and modes are analyst inputs derived
from disassembly, literal pointers and vtable entries. The CLI independently
decodes instructions given those inputs. The original PT_LOAD and all B bytes
are preserved. The exporter rejects labels on an unknown digest.

## Results and limitations

| Entry | Zword 0.2.1 observed | Limit |
|---|---|---|
| `0x90026FF0` | 27 instructions, direct call to `0x90225FB8` | Indirect call at `0x9002702C` unresolved |
| `0x900271A4` | 25 instructions, same direct call | Indirect call at `0x900271DA` unresolved |
| `0x900272A6` | Direct calls to `0x90225F34`, `0x90225F3C`, `0x902744D0` | No kernel ABI inferred |
| `0x90027316` | Direct call to `0x90225FD0` | Target behind the veneer requires literal decoding |
| `0x9025A85E` | `tbb [pc, r1]` at `0x9025A86A` | No table successors in the graph |
| `0x901AA5EE` | Indirect calls at `0x901AA602` and `0x901AA60E` | Runtime receiver unknown |
| `0x900766C0` | 183 instructions including calls to `0x90255E56`, `0x9026B226`, `0x90256208` | `blx r2` at `0x900767D6` unresolved |
| `0x90252D9E` | 5 instructions including `tbb [pc, r1]` | Raw code translation needs an explicit table walk |
| `0x90254DD4`, `0x90254F36` | `tbb [pc, r5]` at `0x90254E18` and `0x90254F60` | Both blocks have empty successor lists. [Decode all 58 indices separately](menu-event-state.md) |
| `0x900EE2FC` | Two TBB sites at `0x900EE322` and `0x900EE344` | Check message indices and literal values separately |
| `0x900EFE0C` | 38 instructions including a call to `0x9012A7B6` | [Case 4](gui-message-paths.md) has several conditional exits |
| `0x9012A7B6` | 12 instructions, no call targets | Five stores of word-sized values do not establish display output |
| `0x9003344E` | 33 instructions including two PC-relative branches at `0x90033474` and `0x90033838` | Both unresolved. [Factory index](menu-factory.md) recovers the case targets |
| `0x9005FEEA`, `0x90076128`, `0x900791A2` | Direct calls to `0x900F01A8` and their respective constructors | Each path depends on an indirect call before construction |
| `0x9005FF36` | Direct call to `0x90255E56` | Actual sequence of views is unknown |
| `0x90074826` | Calls to the property reader, formatter and string copy | Which branch runs depends on the selected row and property 0x630 |
| `0x9017A89C`, `0x9019B378` | `blx r3` at `0x9017A8E0` and `0x9019B3E0` | Receiver identity requires separate pointer tracing |

The decompiler reported `complete` for the persistent worker despite the
unresolved callback and two partially rendered instructions. It reported
`partial` for the menu function. Use the actual graph warnings and check
the table bytes explicitly. The index-0 return and all 100 menu targets
require a separate check. For A, GNU objdump's MIPS16 decoder remains
necessary for the compact target after the exchange call.
