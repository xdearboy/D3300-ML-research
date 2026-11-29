# D3300-ML research MVP boundary

Target: Nikon D3300 C 1.02 `b860_102.bin`, SHA-256
`c7eb89f1a8e699fdd92c907989682d6d8746a46648436137cbd7e138f9afc3ff`.

## Static chain

```text
GPIO / external source
  -> persistent callback dispatcher (0x900272A6, 32 slots)
  -> input queue / logical-event translation
  -> active-view lookup and menu virtual dispatch
  -> OSD primitive builders (0x903111BC)
  -> COSDDControl batch submission
  -> runtime-selected display helper
```

The ROM proves the control-flow pieces and their table boundaries. It does not
prove a camera-safe insertion point: callback registration changes live RAM,
the callback task context is not an extension ABI, and display ownership and
synchronization terminate at runtime-populated objects.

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
