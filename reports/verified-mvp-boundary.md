# D3300-ML research MVP boundary

Target: Nikon D3300 C 1.02 `b860_102.bin`, SHA-256
`c7eb89f1a8e699fdd92c907989682d6d8746a46648436137cbd7e138f9afc3ff`.

## Independently verified segments

- [Event relay](persistent-callback-dispatcher-trace.md). The repeated
  worker at `0x900271A4` scans 32 slots. Registration is a separate
  routine at `0x900272A6`. Runtime occupancy remains unknown.
- [GPIO and transport](verified-input-chain.md). The GPIO producer sends
  type 2, which bypasses the button translation table. Its dispatch
  depends on a RAM callback. The corresponding physical key and logical
  menu ID remain unresolved.
- [Logical menu input](verified-ui-routing-catalogue.md). A shared
  view method uses a 100-byte table. For 40 indices, a non-null parameter
  selects a call through +0xC4 followed by a tail transfer through +0x40.
- [Drawing records](verified-osd-pipeline.md). The builder at `0x903111BC`
  uses a 10-byte stride. The list consumer at `0x902EDE22` uses 12 bytes.
  Their conversion, origin in a specific menu event and runtime display
  ownership remain unresolved.

The simulator connects these segments for testing. A continuous path from
a physical button to a displayed frame has yet to be demonstrated.

## MVP implementation boundary

Safe to implement and test now:

- host-side module lifecycle matching the persistent dispatcher shape;
- logical event and menu contracts already covered by the simulator;
- host OSD records with explicit bounds checks;
- evidence tooling and regression tests keyed to the firmware SHA-256.

Not safe to implement against the camera from ROM alone:

- replacing or writing callback slots;
- claiming a physical button identity;
- injecting records into the active OSD buffer;
- calling the dynamic display veneer or RAM callback table.

Status: research architecture is usable in the simulator; installable firmware
and a safe ARM hook remain deliberately out of scope until runtime evidence is
available.
