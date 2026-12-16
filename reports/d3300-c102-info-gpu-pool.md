# D3300 C1.02: INFO source values from the stock graphics pool

Both source values for ordinary INFO now originate in the actual code and
ROM data, not fixture-chosen numerical values. Only **metadata**
is executed. The derived addresses are never mapped or dereferenced,
and no GPU rendering or display-device access is performed.
[Reproducible evidence](verified-unicorn-info-gpu-pool.json).

1. Graphics initialization `0x90169286` feeds the six width/height records
   at `0x9145D368` to `0x9029EA3C`. It then calls `0x9029EB28` with
   stock base `0x2E82AC00` and the owner table destination.
   Under Unicorn, the planner constructs exactly 24,633,344 bytes of
   regions and overhead. The independently calculated sizes/addresses
   match the original calculations for all six entries.
2. The address planner is split at `0x9029EB80`, the platform display
   call. After the split the provisional volatile registers are replaced
   with sentinels: no result from that hardware-facing call is simulated
   or used by the verified writer. The original continuation writes the
   six computed addresses at `0x9029EBA2`. A requested count of five
   rejects and clears the control count rather than inheriting six entries.
3. The actual device-zero branch `0x90154444..74` selects entries 2 and 3
   through the stock getter `0x9016930A`. Its values are
   `0x2F911400` and `0x2FA62C00`, each from a planned 720×480
   four-bytes-per-pixel-sized interval. These are storage-planning dimensions,
   not a claim about the physical LCD resolution, colors, or layout.
   Device 2 selects a distinct pair (entries 0/1).
4. The stock mode-zero `DrawBufferCreate` descriptor encoder
   `0x9029EBAE` emits attributes `0x3100` and `0x3101` for those
   two values. The firmware's A32 surface initializer `0x916493F8`
   records both attributes and writes them to surface +88/+92 under its
   preconfigured storage branch. No generic GPU allocation result has
   been assumed. The original A32 query returns those identical values
   in its respective selector branches.

Verified executed sections: 146 stock instructions for the size planner,
28 and 62 either side of the unexecuted platform call, 18 for pair
selection, 22 for attribute emission, 57 for attribute interpretation,
21 for recording the pair, and 37/35 for the queries. Every code window is
exact stock C1.02 B. Stack and previously established structure contracts
are supplied at boundaries; this is not a whole-system run.

The next question is which stock GPU operation writes actual INFO draw
pixels to the selected buffer and when that buffer first reaches its
display queue. A value in a graphics descriptor is not a visible frame.

```sh
python3 -B tools/d3300_unicorn_info_gpu_pool.py "$D3300_B_FIRMWARE" \
  | diff -u reports/verified-unicorn-info-gpu-pool.json -
python3 -B -m unittest -q tests.test_b_thumb_caption_probe
```
