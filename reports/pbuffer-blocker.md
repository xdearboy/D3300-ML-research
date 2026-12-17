# Nikon D3300 C1.02 B: original image-pbuffer creation is GPU-synchronous

The stock 480×40 warning image passes EGL validation but **its pbuffer never
returns and is not made current** in this replay. The constructor needs a
graphics completion **before** a continuous OpenVG paint batch can run.
The separate prior glyph-geometry and clear-only experiments do not satisfy
this dependency. No glyph pixels are inferred.

## Observed native path

The guarded warm fixture uses the exact known B and prior original image
allocation. It explicitly supplies an already-running graphics/platform
state, an isolated heap and an old EGL wrapper referring to the previous
verified native VG context that owns the image. The new EGL record, config
selection, context and attempted surface construction are original code; no new
pbuffer, attachment or GPU status is seeded.

1. Stock display initialization at `0x91649130` registers the display and
   its actual 30 unmodified config records at `0x100F0928`.
   Original `eglChooseConfig` at `0x916475BC`, using the exact INFO
   attributes at `0x100E0504`, picks ID 23 (`0x100F1480`) in 1,553
   instructions. Its native config record has one sample buffer and four
   samples. Original OpenVG API selection and new EGL + VG contexts complete.
2. The actual `0x91648044` image-pbuffer API accepts display, token
   `0x3096`, the real stock-created image handle `0x2403BE10` and that
   config. At `0x9164B09C` and `0x9164B0E8` the stock code verifies the
   image registration and compatible format. Null client image returns
   `0x300C`; an unregistered config returns `0x3005`. Both controls leave
   the original command count unchanged.
3. The real constructor at `0x9164A21C` takes the auxiliary multisample
   allocation branch `0x9164A58C → 0x9165A67C`. That allocator calls
   `0x9165D004` at `0x9165A6C4`; its original current-VG flush reaches
   `0x9161B72C → 0x9163F4D4`. The pending native ring keeps all 59
   earlier clear words and appends eight state/flush words, for a total of
   67. These are **not** glyphs and are not accepted by the clear-only model.
4. After 1,048 original instructions, the invocation reaches the graphics
   poll function `0x9164F74C` with offset 32 and bit value 2.
   Continuing unchanged trips the memory guard at the actual read
   `0xA1100020`, ROM `0x9164F754` (B offset `0x0162F754`). The
   previous EGL wrapper and its previous VG context are still active.
   No `eglMakeCurrent` on the new object was attempted; there was no valid
   returned pbuffer to pass.

## Ready-only trace of the same submission

Run the optional `--capture-ready` case to continue the **same native
pbuffer constructor**, which regenerates the same 67-word batch rather
than staging test words in the generic submit helper. The emulated
device supplies only `status+0x20 = 0` (not busy); the host also declares
hardware backend mode and a synthetic semaphore ID. No completion status,
interrupt or kernel return is supplied.

After 1,121 original instructions the call stops at the instruction that
would enter the kernel semaphore wait (ROM `0x9164F78C`). In order the
original firmware checks status, writes the completion bit `0x01000000`
to acknowledgement and mask offsets `+0x10` and `+0x0C`, then writes
`+0x50 = 0x2DD00000` and `+0x54 = 66` (count minus one). The original
wait requests one count of the configured A3DSEM with an indefinite
timeout. The 67 exact words are still pending in slot zero, and the old
EGL/VG context is still current. This proves CPU-side submission order
for **clear plus flush**, not device consumption or glyph submission.
It does not establish a first frame, real or emulated.

## Replay the completion handler from this submitter's state

`--capture-irq` includes the ready-only run, then forks three small,
independent Unicorn handler-body slices from its **one** stopped wait.
Driver aperture and semaphore ID, both masks, old acknowledgement, address,
count, ring header and packet bytes are copied from the waiting CPU, not
regenerated from expected constants. Code is from the unmodified B image.
Each new handler slice has a fixture stack and receives a host-supplied
status at device offset `+0x14`. This is a snapshot join, not an IRQ
delivered to a running kernel.

| Injected status | Original handler instructions | Device writes observed | Stops before |
| --- | ---: | --- | --- |
| 0 | 10 | none | exit path |
| unrelated bit (2) | 10 | none | exit path |
| masked completion (0x01000000) | 50 | `+0x10 = 0x01000000`, **then** `+0x0C = 0` | signal the same semaphore, count 1 |

The acknowledgement register already contained this bit at entry. Reading
its final value could not distinguish a fresh acknowledgement; the memory
write hook records actual stores and their order. The command memory is
read-only in the fork. The body starts after the platform IRQ entry wrapper.
No kernel signal/wait or scheduling is executed, no task resumes, and the
test does **not** make the device consume the packet or change pixels.

The smallest missing link for a hardware-backed claim is independent
evidence that the device consumes **this** 67-word batch and asserts that
status. A separate kernel signal/wakeup trace would settle CPU resumption
but would not establish consumption. Neither experiment demonstrates an LCD
frame or the order of the camera's first screen.

## Minimum next evidence

- Independently establish what the **combined 67-word batch** does, including
  the observed suffix and actual bulk completion contract. Static code after
  the poll programs command address, count and an interrupt mask, then waits.
  Simulating a ready bit, reusing the 59-word model, switching to a different
  config with fewer samples, or inventing an image/context will not establish
  stock INFO behavior.
- Show that original allocation returns a multisample auxiliary surface and
  that the returned descriptor keeps the real color image's address and its
  auxiliary state. Then original `eglMakeCurrent` at `0x9164799C` must
  validate and install that very returned object, not a synthetic parameter.
- Only then capture a continuous true glyph paint/state batch. The earlier
  165-word glyph packet remains independently valid geometry, not this
  current pbuffer's rendered output. Even successful CPU paint emission
  would not establish coverage, color channels or output pixels without
  separate device/transport evidence.

## Reproducibility

Use the pinned ARM Unicorn build and genuine B described in the earlier glyph-geometry report. Run from the repository root.

```sh
export PYTHONPATH=/path/to/unpacked/unicorn-wheel:$PWD/tools
export LIBUNICORN_PATH=/path/to/pinned/arm/unicorn/build
python3 -B tools/probe_pbuffer_native.py "$D3300_B_FIRMWARE" \
  | diff -u reports/verified-pbuffer-blocker.json -
python3 -B tools/probe_pbuffer_native.py --capture-ready "$D3300_B_FIRMWARE"
python3 -B tools/probe_pbuffer_native.py --capture-irq "$D3300_B_FIRMWARE"
```

All tracing is local/offline with explicit executable ranges and per-slice
wall/instruction caps. This handoff contains source and normalized outputs
only; no distributed firmware, camera access, hardware fills, or target interrupts.

### CPU-side retirement after one modeled wait return

`--capture-resume` continues the exact suspended CPU after the joined handler
test. Only the matching modeled completion can take this path; the zero and
unrelated status controls run the original handler, do not signal, and leave
the submit suspended. For the matching case the fixture transfers the handler's
mask/ack writes and models a successful kernel return at the original call
boundary. All subsequent instructions are stock, on the saved CPU, under the
same execution and memory guards.

The CPU executes 48 instructions from the wait continuation through the
submit epilogue boundary. It clears the submit flag and mask, retires all 67
words, advances from slot 0 to slot 1 using the existing fixture slot table,
and leaves the old command words and current EGL/VG contexts unchanged. The
probe stops before the submit's final return instruction.

This demonstrates CPU-side bookkeeping conditional on a successful wait. It
does not execute the kernel scheduler, prove independent GPU completion or
consumption, return a pbuffer, bind the new context, or produce LCD pixels.
The next boundary is the caller after the submit epilogue, not the physical
screen.

```sh
python3 -B tools/probe_pbuffer_native.py "$D3300_B_FIRMWARE" --capture-resume
```

### Original return reaches a second status dependency

`--capture-caller` starts from the same modeled wait return, but also runs the
stock submit epilogue and follows its original stacked return address. In
five more instructions it unwinds a 16-byte frame, restores r4–r6, reaches the
post-flush caller and computes the address for another graphics status read.

Execution stops **before** the load at ROM `0x9164F720` targeting
`0xA1100020`. The unexecuted caller instruction at `0x9163F598` tests
`0x2A4`, unlike the pre-submit ready check of bit 1. The proof deliberately
does not reuse the initial ready seed to answer this later query. The ring
remains retired and the old graphics contexts remain current.

The missing input is the device state after retirement, not a guessed return
address or stack value. The checkpoint does not advance pbuffer construction
past that graphics poll, generate any additional completion, or prove pixels.

```sh
python3 -B tools/probe_pbuffer_native.py "$D3300_B_FIRMWARE" --capture-caller
```

### Independent callers support a shared engine-state check

A static scan of the stock B ROM window `0x91610000–0x91660000` finds 42
aligned candidate instruction sequences that select offset `0x20`, call
the same access routine, and test `0x2A4`. 31 have an immediate nonzero
back-edge to the same status read; nine have such a back-edge with intervening
instructions, and two have another branch form. These are pattern counts,
not a complete control-flow index or runtime execution count.

- The routine at `0x9164381C` reaches its own `0x2A4` loop at
  `0x91643838` on a straight-line entry that does no call or submit. Setup
  and resource allocation calls are downstream, not prerequisites for this
  copy of the poll. This rules out interpreting the query as an
  acknowledgement reserved for the pbuffer packet.
- The alternate submit routine entered at `0x91618F90` also invokes the
  same wait wrapper, and its caller independently polls the same
  `0x2A4` mask after the return. In the pbuffer path the mask gates
  progress to the pending-resource release loop at `0x9163F5A0`.
- Other stock callers extract separate two-bit fields at bits 24–25 and
  26–27 from the same word. A masked-zero result is not proof that the
  entire status word is zero.

This is strong static evidence for a shared engine-state gate (a quiescence
check in those callers), not names for bits 2/5/7/9, their device-side
transitions, or the values the actual GPU returns after this batch.
Independently observing the first `+0x20` value after the completion IRQ,
and any subsequent values until its `0x2A4` bits clear, on an authorized
device trace or validated hardware model would discriminate between
immediate and delayed readiness. No such trace is available here.

```sh
python3 -B tools/d3300_info_gpu_status_callers.py "$D3300_B_FIRMWARE"
```
