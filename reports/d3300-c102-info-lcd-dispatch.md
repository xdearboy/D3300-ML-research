# D3300 C1.02: conditional INFO composition-to-LCD command

The same stock device-control record now connects the conditional GUI composition
callback to the LCD layer method in a bounded host run. The
[evidence ledger](verified-unicorn-info-lcd-dispatch.json) pins the exact C1.02 B
image and records each observed boundary. This is not a complete camera boot.

## What the stock code does

1. On one branch of active-state action `0002`, `0x9165E820`
   tail-calls the A32 composition routine `0x916366FC`. Its late
   callback at `0x9163674C` goes through `0x91618D68` to
   `0x9028E45C`, which uses an optional per-object callback and
   the configured GUI callback at table +36. Boot setup installs the latter
   at `0x9003E932 → 0x9012A482`; its stock Thumb pointer is `0x9012A47D`.
2. The display manager `0x9012A3B0` can use the local layer path at
   `0x9012A472 → 0x9012A2A4` when no secondary source is configured.
   For selected layer index 0, TBB at `0x9012A2B6` indexes DPCN device 0.
   The stock DPCN array installs the LCD singleton at index 0
   (`0x9016701E..24`); the same registry is passed to the receiving task
   by `0x900F461C..20 → 0x9028F356`.
3. `CDPCNLCDCtrl` +0x10 invokes the sender `0x902D4368`, producing
   command `0x20062A09`, service `0x6000002A`, and device byte 0 at +20.
   The sender's TBB case 2 copies the registered context pointer into +8
   and clears the previous field before posting. The lookup for the port
   uses the observed name `DPCNMAIN`; the actual post/scheduling is not
   modeled as a device service.
4. `CDPCNTask` receives the same bytes, checks the service word, and
   derives the same TBB index 2 at `0x9028F9CC`. Branch `0x9028F9EA`
   invokes `0x9028F73A`; it records the same context pointer and calls
   the selected display object's +0x68, `0x902D442C`. This is the stock
   LCD layer processing boundary, not a framebuffer pointer.
5. **Static only:** within `0x902D442C`, a valid layer, zero controller
   state and successful accessors can reach `0x902D4486 → 0x902D1EDA`.
   Its source update calls `0x902D1B80`, which can call the separately
   [executed source-buffer queue](d3300-c102-display-queue.md).

## Guarded host result

The original code installed the GUI callback in 30 instructions, reached
the LCD sender in 96, packed the command in 16, and the receiving task
reached the real LCD layer method in 74. The host explicitly supplies
preselected layer index 0, an already initialized local-layer fixture and
allocation/delivery of the 24-byte record. The producer fixture does not
render new pixels. The receiving run stops before processing any layer.
A changed service ID returns without registering the context; selecting
the unmodeled alternate controller traps without a fallback.

This proves the command and its two stock handlers agree for this
fixture. It does not prove the camera chooses this branch or displays
the INFO surface first, or reconstruct the live pixel buffer or physical
scanout. The [next checkpoint](d3300-c102-info-gpu-source.md) establishes
the real ordinary INFO layer type and source accessor. It does not fill
the missing surface with a guessed renderer.

```sh
python3 -B tools/d3300_unicorn_info_lcd_dispatch.py "$D3300_B_FIRMWARE" \
  | diff -u reports/verified-unicorn-info-lcd-dispatch.json -
python3 -B -m unittest -q tests.test_b_thumb_caption_probe
```
