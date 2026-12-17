# D3300 C1.02 B: a one-shot source of system key 0x38

**Observation:** a particular input handler can arm the application manager
without a menu, a lens warning or UI event 71. It does **not** enter INFO
itself. The same 32-byte message is compatible with different display data.
No captured power-up input or event order is assumed.

## Repeat

With the local stock decoded B and Unicorn 2.1.4:

```sh
python3 -B tools/d3300_unicorn_info_kr_record.py "$D3300_B_FIRMWARE"
python3 -B -m unittest -q tests.test_b_info_kr_record
```

[Checked output](verified-info-kr-record.json). Offsets are bytes. Steps
cover the decoder call, not the constructors or later port binding.

## What was executed

1. Reset-copy row 0x903531F8 maps zero at 0x916C9350 to 0x1013F3D0.
   The constructor slice at 0x9013BDF8 builds CKRRCInfoDispData at
   0x10492714 with kind 45, size 50, group at +700. Vtable 0x9151F740
   +8 initializes ten ring slots; +24 copies a supplied record; +28
   (0x9019CD66) advances the other cursor, decodes, and consumes that slot.
2. As in [the 724 check](d3300-c102-info-724.md), the stock initializer
   copies both default data areas and builds the product operator. The
   group setter 0x90166252 calls 0x90169A28, using table 0x914ED324.
   Each record invokes 79 typed assignments at 0x9016981C. We compare
   all 75 word and four byte destinations with their decoded source.
   In particular the low five bits of byte 0, here **0 or 2**, produce
   property 44 = **0 or 1** at 0x103DF4BC. Property 724 stays at 1.
3. At 0x9019DE68 the handler checks the RAM latch. If zero and its +696
   link is present, 0x9019DF06 requests selector 14, argument 2.
   0x9029BF54 case 14 builds 0x20061A00, subtype 12. If already bound,
   0x9029C146 calls the port handoff 0x9017AB10 immediately. Otherwise
   selector slot +80 points at a copy at +488; invoking 0x9029BE70
   with a port flushes it via 0x9029BE58. Binding again is not tested.
   The decoder writes 1 at 0x9019DF6E even with a null +696 link.
4. Manually transfer those bytes to 0x903207B8, not a synthetic key.
   Subtype row 0x9145EFD4 returns 0x38; 0x9024165A dispatches to service
   3 and AppInitial slot +0x108. 0x903327B8 changes AppManager +944
   from zero to one. The callback at +32 returns 0xF0000005; the state
   remains Initial. This is separate from the [71 latch](d3300-c102-info-start-event.md).

## Controls and limits

| First record | Second record (opposite field) |
|---|---|
| Port bound, field 0: handoff now | 44 becomes 1, no new selector 14 |
| Object linked, port unbound, field 2: handoff at bind | 44 becomes 0, no new selector 14 |
| Object link missing, field 2: no handoff | Link and bind, 44 becomes 0, still no selector 14 |

Inputs are 50 zero bytes except fields at offsets 0 and 38 (30 at offset 38).
Changing byte 38 to 0 takes the fallback at 0x9019DBE0. Separately, returning
an error from notification flush at 0x901329D8 also gives decoder status
0xF0000009. **Both still reach handoff.** Seeing the event does not certify
that upstream data was good.

Supplied: the object links, preallocated 1024-byte scratch area, manager
vtable and mutex state. Lock/unlock, change notifications (0x9013291C and
0x901329D8), and port handoff returns are modeled. No task or transport
runs between slices. The true field values, which record arrives first,
and the order relative to application suspend/resume remain open.
