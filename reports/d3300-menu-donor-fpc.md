# D3300 MENU: rear flex and candidate mainboard socket

2026-12-12 · Photos only. **Two rows of 35 visible positions** agree across
the loose flex, an installed rear cover and a candidate mainboard socket.
The MENU contact number, pin 1, Nikon assembly number and revision are **unknown**.

## Locating the switch

In the [Nikon manual, PDF p. 23](https://download.nikonimglib.com/archive2/E7vrv00ZwHJt02sHgtZ15XIHOb30/D3300RM_%28En%2903.pdf#page=23),
MENU is second from the top in the column of five left of the LCD.
On the [loose flex, switch side](https://i.ebayimg.com/images/g/UzoAAOSwddBe6oEr/s-l1600.jpg)
that puts the likely dome near (340, 620) in the 1600 × 1200 image, just
above the first hole between domes two and three. The narrow strip appears
on the right in a [second donor's reverse view](https://i.ebayimg.com/images/g/VBgAAOSw1aFZjXB-/s-l1600.jpg)
([switch side](https://i.ebayimg.com/images/g/vksAAOSwjn9ZjXB8/s-l1600.jpg)).
The fold obscures the traces. The [loose donor listing](https://www.ebay.co.uk/itm/283917980236)
identifies it as a D3300 rear cover flex. `NKD3300-002-201706` is the seller's SKU.

## Reproducing the count

Use the original JPEGs below without rotation or resizing. A and B show
the black connector on the wide folded tail, separate from the LCD ribbon
socket. C shows the horizontal black socket above and right of the Toshiba chip.

| JPEG | x range | baseline y | row offsets | T | first…last x of peaks |
|---|---|---|---|---:|---|
| [A: loose flex](https://i.ebayimg.com/images/g/5rgAAOSwNK5e6oEv/s-l1600.jpg) 1600×1200 | 947…1125 | 516→469 | −4…−1, 9…12 | 85 | 963…1103, 968…1108 |
| [B: red cover](https://i.ebayimg.com/images/g/kesAAOSwAFRiXqrk/s-l1600.jpg) 1181×1181 | 933…1094 | 655→649 | −1…1, 11…14 | 145 | 943…1080, 948…1086 |
| [C: mainboard](https://i.ebayimg.com/images/g/NGcAAOSwMMdjWBoC/s-l1600.jpg) 1200×1200 | 862…989 | 518→519 | 5…11, 19…24 | 55 | 865…985, 866…986 |

Coordinates start at the upper left (0, 0). All ranges are inclusive.
With Pillow RGB and NumPy, use `x = arange(x0, x1+1)` and
`y = rint(linspace(y0, y1, len(x))).astype(int)`. For each row, average
the green channel at `(x, y+d)` over its offsets `d` to get profile `z`.
Count interior samples where `z[i-1] <= z[i] > z[i+1]` and `z[i] > T`.
Each of the six profiles gives 35 peaks. Adjacent peaks are 4–5 pixels
apart in A and B and 3–4 in C. The windows and cutoffs are photo-specific.

SHA-256 of the JPEG bytes:

```text
A  2148b2167de2f29c047a4cc85bc4cef7534ccab1e55c21afe6a2309178257cbc
B  4d279274ea3d518fca8e3e98a2b38e10887a657e5a75c82ff52290e828b5c856
C  26152ba02d706a9a4e3b3b42ed0bf8d4118d107eefb84b08046f2c487c51fec8
```

## Electrical attribution remains open

This is evidence for a mating pair by geometry, not a pinout. A photo
of the same donor with the fold clear, visible revision marks and a pin-1
reference would resolve orientation. A revision-matched schematic or
documented end-to-end continuity record is needed to link MENU to a
connector position and then to a processor input. `K15` is a package ball,
not a connector number. [PG3 → 0x05](D3300_PHYSICAL_INPUT_EVIDENCE.md)
remains a firmware candidate; physical validation stays at **0/4**.
