# C1.02 B: pbuffer allocator's pre-submit command suffix

Input: original stock B, 23,854,986 bytes, SHA-256
`c7eb89f1a8e699fdd92c907989682d6d8746a46648436137cbd7e138f9afc3ff`.
All addresses are ROM coordinates (subtract `0x90020000` for file offset).

| Command indexes (zero-based) | Words | Original ARM caller and register/value arguments | Guarded trace indexes at the final word store helper |
|---|---|---|---|
| 59–60 | `46041001 00000000` | `9161B73C → 9161F48C`, `(0x41,0)` | 840, 858 |
| 61–62 | `48318001 00000001` | `9163F588 → 91641064`, `(0x318,1)` | 906, 925 |
| 63–64 | `46041001 00000000` | `9163F4E0 → 91641094`, `(0x41,0)` | 963, 982 |
| 65–66 | `48022001 00000001` | `9163F4EC → 91641064`, `(0x22,1)` | 1018, 1037 |

Native encoders compute `word = base | ((arg & ~0x000ff000) << 12)`,
followed by the second argument verbatim. The two 0x46 encoders load
the same literal `0x46000001` at `9161F650` / `916410CC`;
the 0x48 encoder uses immediate `0x48000001` at `9164107C`.
Both software append paths resolve to the same queue base/count
`10128BA4 / 10128B9C` (different representations), and call the
actual memory-write helper `9164F41C` twice for each pair. These
are packed GPU state-register selector/value pairs, **not four
separate MMIO writes, glyph vertices, or observed GPU state changes**.
Selector names and device-side meanings are not proved.

## Completion contract, static continuation only

1. `9163F4F8 → 9164F74C` waits until **bit 1 clears** on
   `A1100020` (instruction `9164F754`). This is a **pre-submit**
   readiness poll, distinct from the completion interrupt. Current run
   ends here without a read result.
2. On the unexecuted continuation, `9163F500` enables interrupt mask
   `0x01000000` through `9164F7A8`: OR into mask mirror
   `10138C88`, acknowledge that bit via offset `+0x10`, then
   write mask to `+0x0C`. `9163F510/524` program `+0x50`
   (queue base) and `+0x54` (words minus one); at this stop the
   inputs imply `0x2DD00000,66`, not observed register writes.
3. `9163F528 → 9164F768` takes the infinite wait (configured
   semaphore from `1013DBB8`, count 1, timeout -1) unless backend
   mode is 2. Existing stock driver evidence names the semaphore
   `A3DSEM` and identifies registered IRQ 159, handler `9164F844`.
   Static handler reads status `+0x14`, intersects it with
   `10138C88`, clears matching bits and acknowledges them through
   `+0x10`, writes remaining mask to `+0x0C`, with readbacks.
   It signals the *same* semaphore with count 1 only once the mask is
   empty. The submit caller then disables/acks the selected bit,
   resets count and advances the current three-slot ring.
4. `9163F590..59C` additionally polls `+0x20` until
   `status & 0x2A4 == 0` before following the allocator path.
   Clearing just bit 1 is therefore not a complete contract.

No status/IRQ injection here; the original CPU observed only the
67 queued words. The existing INFO IRQ harness is a separate
controlled experiment, not evidence that this packet generates its
completion. The missing independent evidence is graphics-device
semantics: how it consumes this mixed clear/state queue, changes the
readiness/post-flush bits and produces the masked completion. Do not
substitute an unconditional semaphore wake or zeros for those results.

## Reproduction

Run with the same pinned Unicorn environment as [the pbuffer checkpoint](pbuffer-blocker.md), with the checkout's
`tools` directory on `PYTHONPATH`:

```sh
python3 -B - "$D3300_B_FIRMWARE" <<'PY'
import probe_pbuffer_native as p
from d3300_unicorn_hif_glyph import rt
orig = p.run_cpu
pcs = [0x9161B73C, 0x9163F588, 0x9163F4E0, 0x9163F4EC, 0x9164F41C]
def observe(*a, **kw):
    cpu, arm, trace = orig(*a, **kw)
    expected = [[818], [880], [937], [992], [840,858,906,925,963,982,1018,1037]]
    actual = [[i for i, pc in enumerate(trace) if pc == rt(a)] for a in pcs]
    assert actual == expected, actual
    return cpu, arm, trace
p.run_cpu = observe
p.main()
PY
```
