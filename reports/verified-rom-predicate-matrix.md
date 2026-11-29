# Static predicate-selection matrix

Caller `0x9025B944` clears the top five input bits, requires the resulting row
index to be below `0x675`, and addresses ROM matrix `0x9134D255` with a
123-byte row stride.

Machine-verified inventory:

- 1,653 rows and 203,319 bytes;
- every cell is exactly `0` or `1`;
- 92 unique row masks;
- 1,451 zero rows and 202 nonzero rows;
- at most 17 predicates enabled in one row;
- 103 of the 123 predicate indices are used.

Twenty indices never occur, including 63 and 64: the adjacent predicates that
select `0x031E` and `0x031F`. Their activation therefore cannot come from this
static matrix. The two separately observed RAM matrices are required to know
their post-boot selection context.

`tools/d3300_rom_predicate_matrix.py --verify` reproduces these counts from
the exact C 1.02 image without assigning feature names.
