# Predicate-registry property inventory

The initialized table at ROM `0x916B0228` contains 123 Thumb function
pointers. Automated bounded scanning finds property-query-like instruction
shapes in 102 functions and 74 distinct immediate IDs.

The most repeated candidates are `0x005A` in 25 functions and `0x005C` in 11.
This independently explains why manual analysis repeatedly encountered the two
UI gates. The inventory is deliberately heuristic: nearby `mov/movw r1` plus
indirect `blx` is useful for ranking, but shared branches may be missed and
unrelated virtual calls may be included. It assigns no semantic names.

Use `tools/d3300_predicate_registry.py --verify` to regenerate and verify the
inventory before choosing the next unique cluster for disassembly.
