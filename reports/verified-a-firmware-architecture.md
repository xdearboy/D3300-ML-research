# D3300 C 1.02 — A-firmware architecture check

Target: `a860_010101.bin`, SHA-256
`686b727ecc0ec7296772f3cdb0cee48086c60836ea2073e9f6e17e755c36c807`.

The A component contains **big-endian MIPS32 and compact MIPS16 code**.
The working address model is `0xBFC00000 + file offset`. The first
instructions form the absolute target independently of that model.
Disassembly used Capstone 5.0.7 in MIPS32 BE and GNU objdump 2.44
in both MIPS32 BE and MIPS16 BE. No code ran on a camera.

## Reset and initialization

```text
offset  word      MIPS32
0000    3c1abfc0  lui   k0,0xbfc0
0004    275a0500  addiu k0,k0,0x500
0008    03400008  jr    k0
000c    00000000  nop
0500    401b6000  mfc0  k1,$12
0504    3c1a0008  lui   k0,8
0508    037ad824  and   k1,k1,k0
050c    13600005  beqz  k1,0xbfc00524
0510    00000000  nop
0514    3c08bfc0  lui   t0,0xbfc0
0518    25084e20  addiu t0,t0,0x4e20
051c    01000008  jr    t0
0520    00000000  nop
```

The first jump computes `0xBFC00500`. At file offset `0x500`, CP0 register
12 bit 19 selects the path. Set leads to `0xBFC04E20` (stack frame and
saved registers at offset `0x4E20`). Clear leads to stores including
`sb` to `0xFF004F03` and `0xFF004F07` and `sw` to `0xFF00110C`.
At offsets `0x564..0x57C` loads from `0xBFC04804` and `0xBFC04808`
use values `0xFFFFF29C` and `0xD48`. Their sum aligned down to 8 bytes
gives SP `0xFFFFFFE0`. Offsets `0x5A4..0x5A8` form GP `0x8000`.
These references support the mapping. The complete runtime map and
the peripherals behind the stores remain unknown.

## Mixed instruction widths

The original sample at file offset `0x800` is MIPS32.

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

The proposed code/data split at offset `0x10000` fails a direct call check.

```text
00500c  0ff0140d   jal   0xbfc05034
005068  77f04482   jalx  0xbfc11209
00506c  34040002   li    a0,2           # delay slot
011208  67e4       move  a3,a0
01120a  f000 1012  b     0xbfc11233
01120e  6a01       li    v0,1
011210  cb40       sh    v0,0(v1)
011212  e8a0       jrc   ra
011214  6a02       li    v0,2
011216  f7ff 101b  b     0xbfc11211
01123a  7401       cmpi  a0,1
01123c  f7ff 6007  bteqz 0xbfc1120f
011240  7702       cmpi  a3,2
011242  f7ff 6007  bteqz 0xbfc11215
```

GNU objdump tags compact targets with bit 0. The instruction bytes begin
at the even address `0xBFC11208`. The exchange call, comparisons, shared
store and compact return support MIPS16 decoding. The [TX interpretation of the destination](a-compact-selector.md)
resolves the literal conditionally. The generic MIPS16 decoder differs at
`0xBFC11232`. Further MIPS32 epilogues restore registers and end with
`jr ra` and a stack adjustment in the delay slot at offsets
`0x15628` (+16) and `0x61B18` (+88). No uniform ISA or data classification
is justified across this region. Neither CPU model nor ownership of power,
shutter, lens, or interprocessor communication follows from these samples.

## Reproduce

Use a GNU objdump build with MIPS support. The tests only need Python.

```sh
export D3300_A_FIRMWARE=/path/to/a860_010101.bin
python3 -m unittest discover -s tests -p test_a_architecture.py
objdump -b binary -EB -m mips:isa32 -D --adjust-vma=0xbfc00000 --start-address=0xbfc05034 --stop-address=0xbfc05070 "$D3300_A_FIRMWARE"
objdump -b binary -EB -m mips:16 -D --adjust-vma=0xbfc00000 --start-address=0xbfc11208 --stop-address=0xbfc1125c "$D3300_A_FIRMWARE"
```
