# D3300 C1.02: first firmware CPU probe and emulator feasibility

## What runs

The reduced, dependency-free Thumb-2 opcode interpreter reads and executes the **unchanged** 52-byte window at ROM `0x90165964..0x90165998` in stock component B (file `0x00145964..0x00145998`, exclusive end). The image is 23,854,986 bytes, SHA-256 `c7eb89f1a8e699fdd92c907989682d6d8746a46648436137cbd7e138f9afc3ff`. This is an original decoder loop with seeded registers, not an emulated call from reset. The host contributes only a source pointer, font-table pointer, destination pointer, byte count and zeroed indices. It supplies no output text to the engine.

| Stock caption | Input bytes | UTF-16 units | Executed instructions | Result |
|---|---:|---:|---:|---|
| English ID 150 | 17 | 17 | 204 | Lens not attached |
| Russian ID 150 | 25 | 23 | 286 | Объектив не присоединен |

Both terminate at `0x90165998`. The synthetic sequence `24 87 22` checks one index of each width and decodes to `AЖ`; a truncated index, unmapped synthetic address, and depleted instruction budget stop the probe. Early termination, output-length mismatch and unknown opcode are errors. No firmware is copied into Git.

The small interpreter is an executable check on prior static work, not a general ARM implementation. **An independent run with official Unicorn 2.1.4 confirmed the same stock outputs and instruction counts** from the exact B image. The engine was used from a temporary isolated copy of the hash-verified wheel, not a system installation. Its mixed-width control executed 29 instructions; all three negative controls trapped as expected. [Machine-readable run](verified-unicorn-caption.json).

### Complete lookup and return

The second Unicorn harness runs both entire stock functions: lookup `0x90165AE8..0x90165BAC` and decoder `0x90165904..0x901659AE`. The simulator supplies ABI inputs (resource ID, locale selector, an output pointer, stack and empty cache), not a selected byte span. The stock code chooses the locale/offsets, walks the symbol loop, returns its UTF-16 pointer and writes font metadata. English ID 150 takes **309** instructions and returns 34 bytes; Russian takes **391** and returns 46 bytes. Warm repeats return the same buffers in **94** instructions each, bypass the symbol loop, and preserve cache bytes. A second resource occupies its own slice after the first. The call restores SP and r4–r11; no undocumented call targets are allowed.

For the tested locales both return font-data pointer `0x905B8470` and metadata word `0x00029BCD`. The harness does not dereference the font blob or interpret its metadata as pixels. An unmapped metadata-output pointer stops at the stock write `0x90165B58`. The only executable authorization is two windows totalling 366 bytes; everything else is declared read-only data or synthetic caller memory. [Observed run](verified-unicorn-full-text.json).

## Probe input and hard stops

- Thumb little-endian, seeded PC `0x90165964` with stop before `0x90165998`. The [Unicorn API's Thumb sample](https://github.com/unicorn-engine/unicorn/blob/master/samples/sample_arm.c) uses entry address bit zero to select Thumb; the harness follows it with an exclusive stop address. Cortex-A9 is a harness choice, not a positive D3300 chip identification.
- ROM executable-only: exactly the 52-byte slice; ROM read-only: code-unit table at `0x90646ADE`, at most 65,536 bytes. Synthetic VM memory: `r0=0x20002000` with `[r0+4]=0x20003000`, `r2=0x20001000` holding input count, `r7=0x90646ADE`, `r8=0x20000000` holding encoded text. r3, r4 and r5 start at zero. Output is limited to the allocated two bytes per input byte.
- At most 4,096 instructions and 0.25 s per invocation. Nothing outside these ranges is mapped as a hardware device. The Unicorn harness additionally traps access beyond declared region boundaries inside VM-mapped pages. It does not permit exceptions or synthetic success reads from unknown MMIO.
- The bundled report carries coordinates, selected conclusions and tests only, not the stock ROM or glyph data.

```sh
export D3300_B_FIRMWARE=/path/to/authorized/stock/component-B
python3 -B tools/d3300_thumb_caption_probe.py "$D3300_B_FIRMWARE" | diff -u reports/verified-thumb-caption.json -
python3 -B -m unittest -v tests.test_b_thumb_caption_probe
# With an already authorized, isolated Unicorn runtime:
python3 -B tools/d3300_unicorn_caption_probe.py "$D3300_B_FIRMWARE"
python3 -B tools/d3300_unicorn_full_text.py "$D3300_B_FIRMWARE" | diff -u reports/verified-unicorn-full-text.json -
```

For an independent engine use the authorized, isolated [Unicorn 2.1.4 CPython x86-64 manylinux wheel](https://pypi.org/project/unicorn/2.1.4/#unicorn-2-1-4-cp37-abi3-manylinux-2-17-x86-64-manylinux2014-x86-64-whl); its published SHA-256 is `9d6e6dea140560de4ebd8446661f7ef84a357d428c14a3ef09dacd306ec8c239`. No system installation is required. The CLI does not fetch a dependency or firmware.

## What a camera emulator still needs

| Part | Evidence | Limit |
|---|---|---|
| B | Little-endian ARM exception vectors, independently decoded A32/Thumb code and the stock loop above. The verified boot-state route leads to a conditional LCD command and separate GUI surface/queue path. | Firmware-update B is not a full board image. Exact initial hardware state, boot ROM handoff, CPU variant, timers/interrupts and reset-order dependencies are not independently observed. |
| A | Historical exact-image static reports match a big-endian Toshiba TX19A/H1-compatible instruction stream and logical Kr exchanges with B. For these experiments A input was not necessary and was not loaded. | A plain MIPS executable is not a model of TX16/TX-specific instructions, GPIO, HSIO or physical switch wiring. The existing [Kr evidence](ab-serial-and-version.md) is a protocol hypothesis with matched words, not a captured board trace. |
| Display | [Verified INFO GUI queue](verified-info-gui-queue.json) reaches the rendering callback interface and a conditional surface request. | It does not identify a physical D3300 first scanout address, format, trigger, or its delay. Neither the decoder output nor a host-drawn simulated screen proves camera pixels. |

[QEMU's Arm documentation](https://www.qemu.org/docs/master/system/target-arm.html) explicitly requires a machine/board model, so selecting an ARM CPU on its generic `virt` board is insufficient. [qemu-expeed](https://github.com/abaeyens/qemu-expeed) demonstrates a tailored Z 6II/dual-EXPEED 6 board, not the D3300. The [D750-QEMU primary project](https://github.com/LuoStickmin/D750-QEMU) documents assisted execution and what its sample LCD test proves, not a booting D3300. Neither target's MMIO addresses or boot helpers should be imported as D3300 facts.

Next useful target: a **host-assisted B-only render** driven by an observed stock GUI message and a narrowly modeled surface. The acceptance criterion is a stock firmware-generated text/blit result from the corresponding routine, with unknown accesses trapped. Start from the observed font metadata and its first read in the rendering side; confirm its layout and a writable surface before extending emulation. Separately, natural power-on remains blocked on validated reset/hardware context, D3300-specific MMIO and first framebuffer evidence; adding a second CPU is justified only where a proven call or queue requires it.
