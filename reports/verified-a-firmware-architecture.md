# D3300 C 1.02 — A-firmware architecture check

Target: `a860_010101.bin`, SHA-256
`686b727ecc0ec7296772f3cdb0cee48086c60836ea2073e9f6e17e755c36c807`.

The A component is **MIPS32 big-endian**, not ARM. At file offset `0x800`,
big-endian decoding produces coherent MIPS instructions:

```text
0x0800  jr    $ra
0x0804  nop
0x0808  jr    $ra
0x080c  move  $v0, $zero
0x0810  ori   $t2, $zero, 0x22
0x0814  lui   $v1, 0xffff
0x0818  sw    $t2, 0x4524($v1)
0x0824  jr    $ra
0x082c  mtc1  $a0, $f0
0x0834  mul.s $f0, $f0, $f2
```

Little-endian MIPS decoding at the same bytes produces incoherent control
flow, so the endianness is independently selected by instruction validity.
The A image has no verified load base or runtime map in this repository yet;
those must not be inferred from the ARM B map. Therefore A-side UI hooks and
addresses remain a separate MIPS reverse-engineering task.
