# Nikon D3300 C 1.02 Firmware Update & SD Card Diagnostic Hook Seams

## 1. Executive Summary

This report documents the reverse engineering of the Nikon D3300 C 1.02 firmware update process, SD card filesystem reader architecture, and internal diagnostic hooks discovered in `b860_102.bin`. 

All findings were obtained via static analysis of the decoded B-firmware image without hardware modifications or live flashing.

---

## 2. Firmware Update Mechanism (`CGPSCProcedure`)

### 2.1 File Candidates
The camera firmware update subsystem searches the SD card root directory (`/sd0/`) for three candidate image files:
- `/sd0/A.BIN` (literal at `0x90136ECC`). The filename alone cannot identify the processor's hardware responsibilities. See [A-image disassembly](verified-a-firmware-architecture.md).
- `/sd0/B.BIN` (Literal address: `0x90136ED8`): B-firmware / main operating system image.
- `/sd0/C.BIN` (Literal address: `0x90136EE4`): Distortion control / lens database package.

### 2.2 Invocation Seam (`0x90136DA4`)
The entry point is Method 37 of class `CGPSCProcedure` (`14CGPSCProcedure`, vtable at `0x915199B0`, method slot at `0x91519A44`):
```arm
90136da4: push.w  {r4, r5, r6, r7, r8, lr}
90136da8: mov     r4, r0                 ; this pointer
90136daa: mov     r5, r1                 ; session context
90136dac: adds    r0, r0, #4
90136dae: sub     sp, #0x20
90136db0: mov.w   r8, #0xf0000000
90136db4: movw    r1, #0x357
90136db8: bl      0x900e62ac
90136dbc: movs    r1, #5                 ; Command ID = 5 (Firmware Update Verification)
90136dbe: movs    r0, #10
90136dc0: adr     r2, #264               ; -> 0x90136ecc ("/sd0/A.BIN")
90136dc2: strb.w  r1, [sp]               ; sp[0] = 5
90136dc6: strd    r0, r2, [sp, #4]       ; sp[4] = 10, sp[8] = "/sd0/A.BIN"
90136dca: adr     r3, #268               ; -> 0x90136ed8 ("/sd0/B.BIN")
90136dcc: adr     r6, #276               ; -> 0x90136ee4 ("/sd0/C.BIN")
90136dce: movs    r7, #1
90136dd0: strd    r3, r6, [sp, #16]      ; sp[16] = "/sd0/B.BIN", sp[20] = "/sd0/C.BIN"
90136dd4: strb.w  r0, [sp, #0xc]         ; sp[12] = 10
90136dd8: mov     r0, sp
90136dda: str     r5, [sp, #0x18]        ; sp[24] = session context
90136ddc: strb.w  r7, [sp, #0x1c]        ; sp[28] = 1
90136de0: bl      0x902a3cd0             ; Dispatcher
```

### 2.3 Command Dispatch & Header Parser (`0x902A3CD0` -> `0x902A2950`)
- `0x902A3CD0` inspects `r0 = sp[0]` (value `5`).
- `tbb [pc, r0]` at `0x902A3CF4` jumps via entry 5 (`offset 0xAA`) to `0x902A3DA2`.
- `0x902A3DA2` invokes `0x902A2950`, passing the file descriptor structure.
- `0x902A2950` unpacks the file header using big-endian byte-swapping (`ubfx`, `orr`, `lsr` / `rev`) on the header fields:
  - `[r5 + 0x20..0x34]`: six 32-bit fields are byte-swapped before use.
  - Their individual meanings are not established by this routine; in
    particular, the `+0x28` field is not proven to be a digest or signature.

### 2.4 Container Header Format (`0x902E7EA4`)
The parser verifies the inner container structure:
- Root record identifier must be `'M'` (`0x4D`, checked at `0x902E7F10`).
- Sub-records are iterated in a loop up to `r8` sections; each entry must begin with `'S'` (`0x53`, checked at `0x902E7F36`).
- Ghidra's decompiled body returns after processing the records; it does not call
  thunk `0x90226040`.

### 2.5 Read-only trace limits

Ghidra 12.2 decompilation of `0x902A2950`, `0x902E7EA4`, and the called
transfer helpers confirms structural checks for `M`/`S` records. The transfer
helper `0x902E78EC` sends chunks with a trailing byte computed by
`0x902E81CE` as the low 8 bits of the sum of chunk bytes.

This is evidence of a chunk checksum, not cryptographic authenticity. The
decompiled ROM path does not establish whether another component verifies a
signature. Therefore acceptance of modified firmware, safe recovery, and a
usable code-loading path remain unproven. Do not test update files or camera
behavior on the device.

### 2.6 Runtime target correction

The veneer at `0x90226040` branches to `0x10000028`, which maps to copied kernel
code. Its decompiled body adds and removes nodes from a linked list. The GUI
initializer at `0x900FDCD4` calls this helper repeatedly while creating button
objects. This identifies observed list-management use, not update verification.

No direct call from the decompiled update parser to this veneer was found. The
update path's runtime file-transfer callbacks and any separate authenticity
check remain unresolved.

### 2.7 Transport callback and integrity checks

A targeted Ghidra 12.2 trace of the update helpers confirms this transfer path:

- `0x902E7CC6` and `0x902E7EA4` parse `M`/`S` records and pass record data to
  `0x902E78EC`.
- `0x902E78EC` frames data with marker `0xAA`, a sequence byte, a 16-bit length,
  payload bytes, and the trailing additive checksum. Payload chunks are capped
  at 10,000 bytes.
- The packet routine invokes an indirect callback at `context + 0x2C`, passing
  `context + 0x14`, the packet buffer, and its length. In one mode it splits
  callback writes into pieces of at most `0x34` bytes. The target and runtime
  registration of this transport callback are not established; it is not
  proven to be an SD-card file callback.
- The dispatcher reads the first word of the ROM-initialized RAM table at
  `0x1014262C` (`0x104B7F28`) and passes that object to the parser. Its callback
  slot at `context + 0x2C` is `0x104B7F54`, outside the mapped RAM image, so its
  runtime target cannot be recovered from this ROM dump.
- `0x902E8074` sends an 8-byte status command before the parser proceeds.
  `0x902E81CE` computes the trailing byte as the low 8 bits of the payload sum.

No direct signature-verification call was observed in these examined function
bodies. This does not prove that no such check exists: opaque helpers, the
indirect transport callback, and other boot/update stages remain unresolved.
A whole-image string search returned generic MD5/CRC-related library text, but
no connection from those strings to this update path was established.
The separate A image is not covered by this B-ROM trace; its load map and
entry convention are not verified, so checks in A remain possible.

---

## 3. SD Card Diagnostic & Calibration Hooks

Static analysis reveals several hidden file hooks on the SD card mounted at `/sd0/`:

| Path | Address | Handler | Purpose |
|---|---|---|---|
| `/sd0/ReadStep.txt` | `0x902F5F0C` | `0x902F5B0E` | Factory calibration step script (parses decimal step IDs and sets DSP gains) |
| `/sd0/Param.csv` | `0x902F7758` | `0x902F7386` | CSV-formatted optical / lens distortion parameter table |
| `/sd0/Debug.log` | `0x91586772` | `0x91283928` | Kernel cyclic diagnostic logger destination buffer |
| `/sd0/LVRAW/LVRAW.BIN` | `0x9026F588` | `0x9026F1E6` | LiveView RAW frame injection test mode buffer |
| `/sd0/NCFL/NML_28A.ee` | `0x90136644` | `0x90136600` | Non-volatile EEPROM calibration backup image |

### 3.1 Factory Calibration Script (`/sd0/ReadStep.txt`)
At `0x902F5B0E`:
- Checks if `/sd0/ReadStep.txt` is present on the SD card.
- Reads up to 128 bytes into a stack buffer via `0x902B7CD2`.
- Parses numbers using a delimiter parser at `0x902B7D42` into integer fields:
  - Step 1 (`[sp + 0x84]`): Sensor readout mode (`0x902B70F0`).
  - Step 2 (`[sp + 0x88]`): Gain multiplier (`0x902B7114`).
  - Step 3 (`[sp + 0x8C]`): Shutter timing scaling factor written to `[r4 + 0x3C]`.

### 3.2 LiveView RAW Frame Injection (`/sd0/LVRAW/LVRAW.BIN`)
At `0x9026F1C2` (called from `CCIPBController` vtable entry at `0x9151AAA0`):
- Checks for file `/sd0/LVRAW/LVRAW.BIN`.
- If found, opens the stream via `vfunc [r1 + 0xE8]` and queries the payload length.
- Passes the stream data toward object field `[r4 + 0x794]` through `0x902765E8`. Static control flow does not establish that field as a DMA receive buffer or establish the resulting hardware behavior.

---

## 4. Architectural Takeaways for D3300-ML

1. **No firmware-flashing conclusion is authorized by this report**: RAM addresses in the analyzed image (`0x10000000..0x104A0000`) and file-service paths do not prove relocatable module hooks, an executable loader, or a safe camera execution path. Any in-memory-module design remains a hypothesis requiring independent ARM/Thumb, relocation, cache, privilege, and lifecycle evidence.
2. **Standard File Access**: The camera's file system service natively mounts the SD card as `/sd0/` and provides standard open/read/close facilities through `CJAFFSignalEvntPort` and `CGPSCProcedure`.
3. **OSD boundary**: a RAM data structure exists at `0x104A0868`; calling it a framebuffer descriptor table, assigning a pixel format, or mutating it is not justified by this report.
