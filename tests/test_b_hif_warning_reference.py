"""Host-only type-3 reference for the two C1.02 B warning captions.

Run with D3300_B_FIRMWARE, D3300_VERIFY_HIF_FULL=1 and the corrected Unicorn
library from reports/d3300-c102-hif-raster.md. Normal INFO selects type 5:
this checks neither that GPU's output nor panel scanout. No asset is written.
"""

import hashlib
import importlib.util
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from d3300_info_table_evidence import SIZE
from d3300_unicorn_hif_glyph import Fixture
from d3300_unicorn_hif_raster import FRAME, RasterFixture
from d3300_unicorn_info_lens_align import measure, stock_parameters
from d3300_unicorn_info_lens_line import RASTER_SECONDS, compose, native_layout


# Nonzero pixels and SHA-256 of the earlier native-position crop's alpha,
# then the measured disagreement for a deliberate one-pixel overprint.
EXPECTED = {
    3: (2868, "3f45e3440b117bb4e57ffd5a0f586d3fabaf922c58c3f33fbfbb484c50c5e467", 30),
    15: (4596, "d346e2019b6f2b51b71ff535dd755aa4495587837de967bdef5a26eb87f832a1", 69),
}


@unittest.skipUnless(os.getenv("D3300_B_FIRMWARE") and os.getenv("D3300_VERIFY_HIF_FULL") == "1"
                     and importlib.util.find_spec("unicorn"), "requires authorized B and corrected Unicorn")
class WarningReference(unittest.TestCase):
    def test_native_origins_on_shared_software_surface(self):
        with Path(os.environ["D3300_B_FIRMWARE"]).open("rb") as src:
            data = src.read(SIZE+1)
        profiles = []
        font, evidence = native_layout(data, profiles=profiles)
        self.assertEqual([case["language"] for case in evidence["captions"]], [3, 15])
        self.assertEqual(len(profiles), 2)
        for case, (widget, frame, _) in zip(evidence["captions"], profiles):
            with self.subTest(language=case["language"]):
                self.compare_line(data, font, case, widget, frame)

    def compare_line(self, data, font, case, widget, frame):
        sx, sy = case["scale_16_16"]
        params, meta = stock_parameters(data, widget, frame, (sx, sy))
        origins = measure(data, font, case, params)["glyph_origins_16_16"]
        width, negative_height = meta["expanded_renderer_size"]
        height = -negative_height
        visible, rows = meta["widget_size"]
        self.assertEqual((width, height, visible, rows), (480, 40, 416, 40))
        outlines = Fixture(data, font)
        outlines.load_font()
        records = {c: outlines.glyph(c) for c in sorted(set(case["text"])) if not c.isspace()}
        blank = bytes(width*height*4)

        def draw(char, origin, previous):
            # Fresh bounded scratch per call; carry the entire unmodified u32
            # destination across draws. The host flips bottom-up Y, not pixels.
            x, y = origin
            matrix = (sx, 0, x, 0, -sy, (height << 16)-y, 3)
            fx = RasterFixture(data, font, matrix=matrix, wall_seconds=RASTER_SECONDS,
                               viewport=(width, height), initial_frame=previous)
            fx.render(char, expected_outline=records[char])
            return fx.get(FRAME, len(blank))

        surface = blank
        for char, origin in zip(case["text"], origins):
            if not char.isspace():
                surface = draw(char, origin, surface)
        alpha = surface[::4]
        for channel in range(1, 4):
            self.assertTrue(alpha == surface[channel::4], "expected white type-3 coverage")
        self.assertFalse(any(alpha[row*width+visible:(row+1)*width].strip(b"\0") for row in range(height)),
                         "unexpected coverage in the 64 extra columns")
        crop = b"".join(alpha[row*width:row*width+visible] for row in range(height))
        tiled, _ = compose(data, font, case, visible, rows, origins=origins)
        self.assertEqual(sum(a != b for a, b in zip(crop, tiled, strict=True)), 0)
        count, digest, overprint_delta = EXPECTED[case["language"]]
        self.assertEqual(sum(map(bool, crop)), count)
        self.assertEqual(hashlib.sha256(crop).hexdigest(), digest)

        # A max-of-tiles merger cannot generally substitute for the writer.
        # Deliberately overlap the first glyph and a copy shifted by +1 px.
        first = case["text"][0]
        x, y = origins[0]
        moved = (x+(1 << 16), y)
        left = draw(first, origins[0], blank)
        right = draw(first, moved, blank)
        overprint = draw(first, moved, left)
        different = sum(max(a, b) != c for a, b, c in zip(left[::4], right[::4], overprint[::4]))
        self.assertEqual(different, overprint_delta)
