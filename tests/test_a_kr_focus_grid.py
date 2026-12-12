"""Static D3300 A focus-grid shape and directional hypothesis control."""
from collections import Counter
import unittest

from tests.test_b_kr_transport import stock


class KrFocusGrid(unittest.TestCase):
    def test_all_grid_transitions(self):
        image = stock("D3300_A_FIRMWARE", "a860_010101.bin")
        self.assertEqual(image[0x430D2:0x430E6], bytes.fromhex(
            "6a0b ee5c f7d7 4beb f7f5 4b0c e349 446f e269 a280"))
        coords = dict(enumerate(
            ((0, 0), (0, 1), (0, -1), (-1, 0), (-1, 1), (-1, -1),
             (-2, 0), (1, 0), (1, 1), (1, -1), (2, 0)), 1
        ))
        directions = ((0, 1), (0, -1), (-1, 0), (1, 0), (-1, 1), (-1, -1), (1, 1), (1, -1))
        data = image[0xAAFEC:0xAAFEC+88]
        self.assertEqual(tuple(data[::11]), (2, 3, 4, 8, 5, 6, 9, 10))
        totals = Counter()
        for row, (dx, dy) in enumerate(directions):
            for old, new in enumerate(data[row*11:(row+1)*11], 1):
                x0, y0 = coords[old]
                x1, y1 = coords[new]
                if old == new:
                    totals["stationary"] += 1
                elif dx * (x1-x0) + dy * (y1-y0) > 0:
                    totals["forward"] += 1
                else:
                    totals["other"] += 1
        self.assertEqual(totals, {"stationary": 24, "forward": 64})

    def test_internal_geometry(self):
        image = stock("D3300_A_FIRMWARE", "a860_010101.bin")
        self.assertEqual(image[0x9F760:0x9F764], bytes.fromhex("bfcafe18"))
        raw = image[0xAFE18:0xAFE18+22]
        coords = dict(enumerate(zip(raw[::2], raw[1::2]), 1))
        moves = image[0xAAFEC:0xAAFEC+88]
        counts = Counter()
        for row in range(8):
            line = moves[row*11:(row+1)*11]
            cx, cy = coords[1]
            tx, ty = coords[line[0]]
            for old, new in enumerate(line, 1):
                x0, y0 = coords[old]
                x1, y1 = coords[new]
                dot = (tx-cx) * (x1-x0) + (ty-cy) * (y1-y0)
                counts["stationary" if old == new else "forward" if dot > 0 else "other"] += 1
        self.assertEqual(counts, {"stationary": 24, "forward": 64})
