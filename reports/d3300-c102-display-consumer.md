# D3300 C1.02 B: INFO reaches two display register groups

The stock display task consumes the queued INFO source. With a warm driver
and injected status bits, original ARM instructions write **the actual two
pool-derived addresses** into distinct, inert register groups. This narrows
the gap after [queue submission](d3300-c102-display-queue.md). It does not
show a frame on a physical screen. [Replay result](verified-unicorn-display-consumer.json).

| Host-selected order | Register group | Start | Inclusive end | Step |
| --- | --- | --- | --- | ---: |
| Initial, surface +88 | `0xA100B600` | `0x2F911400` | `0x2FA3D3FF` | 2560 |
| Change, surface +92 | `0xA100B620` | `0x2FA62C00` | `0x2FB8EBFF` | 2560 |

The addresses are [computed by stock pool and query code](d3300-c102-info-gpu-pool.md).
The two allocations are 720 × 480 × 4 bytes apart. **That spacing is not
the programmed row step.** Both spans above are 640 × 480 × 4 bytes.
The initial and changed addresses swap when the two query results are
supplied in reverse order. No order is inferred for an actual power-on.

## What executes

1. The logical LCD device 0 acquisition at `0x9011CFAE` selects driver unit
   1 through `0x9003C712`. The copied task and IRQ entries independently
   resolve to `0x9003B04D` (Thumb) and `0x903732B0` (ARM). This differs
   from the previous isolated unit-0/slot-0 queue fixture.
2. The INFO builder at `0x901FAF44` takes the LCD getter path through
   `0x9029B26A → 0x90167038`, not the fallback. The layer config has
   dimensions 640 × 480 and input format 7. The actual table branch at
   `0x90154352` selects `0x9015436E`: native code 3 and four bytes per
   pixel. The initial submission reaches `0x9003BC50 → 0x9003B8E4` and
   fills dimensions and byte step in an initially empty driver row.
3. `DispSetLayerEn` at `0x9003B1D0` defers enable. Registration at
   `0x9011D13E` and start at `0x9003CAC6` install the VSync path. Injecting
   bit 2 at `0xA100802C` four times advances the stock count 4 → 3 → 2 → 1 → 0.
   Only the fourth reaches `0x9003C7B4` and wakes the task with **4**.
   The task visits `0x9003ABF8` and `0x9011CFA0`, enables the layer and
   requests a full update with **2**. The next iteration reaches
   `0x9003D532 → 0x90371800`. Injecting bits 0x10 and 0x20 separately
   runs callbacks `0x903717D0` and `0x9037104C` and fills the first group.
4. The next submission takes `DispChangeSrcBuf` at `0x9003BE12`. The
   original event wrapper sends **0x10** for unit 1. The task copies and
   retires the row at `0x1031AB5C`, preserving the source/cookie pair in
   its snapshot. The range goes through `0x9003D5AA → 0x90372748`.
   An unassigned IRQ bit 0x40 does not call a slot or update either group.
   Bit 0x10 selects `0x903725C0 → 0x903722F4`; the stores at `0x90372548`,
   `0x90372550` and `0x90372534` write start, end and step to group two.
   Bit 0x20 runs `0x90372274 → 0x9003CC90`; both slots are free again,
   the completion semaphore is signaled and driver state returns 5 → 4.

## Boundaries and reproduction

These are bounded stock instruction slices, **not** a continuous boot. The
host supplies the warm unit/profile selection, device directory and object
links, idle peripheral state, kernel handles, uncontended semaphore outcomes,
wake delivery and task/IRQ scheduling. The layer lock and platform GPU
creation are omitted; [post-swap publication](d3300-c102-info-gpu-source.md)
starts with a separately executed query result. No pixel interval is mapped.
The register groups retain writes as plain RAM, with no autonomous latch
transition, real VSync frequency, DMA, GPU drawing, cache alias, panel
timing, color interpretation or evidence of first-frame visibility.

With local authorized decoded B and Unicorn 2.1.4:

```sh
export D3300_B_FIRMWARE=/path/to/b860_102.bin
python3 -B tests/test_b_display_consumer.py -v
python3 -B tools/d3300_unicorn_display_consumer.py "$D3300_B_FIRMWARE" | cmp reports/verified-unicorn-display-consumer.json -
```

The stock replay checks both source orders and the no-op IRQ. Independent
controls omit the second group while its page remains mapped, reject a
missing task wake and enforce the CPU cap. The stock ARM-only build and
wheel agree on the task/IRQ traces and register outputs; the unrelated
initialization slice at `0x9003A608` recorded 465 vs 477 code hooks, so
the ledger reports task/IRQ lengths rather than a misleading total.
Without the image, only input-rejection and report-consistency checks run.
