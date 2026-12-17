"""Checks for the host-only D3300 C1.02 custom text reference."""

import contextlib
import importlib.util
import io
import json
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import d3300_unicorn_hif_custom as custom


class InputPolicy(unittest.TestCase):
    def test_invalid_input_never_reaches_firmware(self):
        with patch.object(custom, "native_layout") as layout:
            for text in ("", " ", "D" * 25, "DEVO\0", "D\n", "Д", "a", "D3VO?"):
                with self.subTest(text=text), self.assertRaises(custom.ProbeFault):
                    custom.verify(b"", text)
            layout.assert_not_called()

    def test_wrong_image(self):
        with self.assertRaisesRegex(ValueError, "exact stock"):
            custom.verify(b"", "DEVO")


@unittest.skipUnless(os.getenv("D3300_B_FIRMWARE") and os.getenv("D3300_VERIFY_HIF_FULL") == "1"
                     and importlib.util.find_spec("unicorn"), "requires authorized B and corrected Unicorn")
class NativeReference(unittest.TestCase):
    def cli(self, text):
        return patch.object(sys, "argv", ["hif_custom", os.environ["D3300_B_FIRMWARE"], text])

    def test_custom_ascii_cli(self):
        output = io.StringIO()
        with self.cli("DEVO / D3VO.RU"), contextlib.redirect_stdout(output):
            custom.main()
        record = json.loads(output.getvalue())
        self.assertEqual(record["text"], "DEVO / D3VO.RU")
        self.assertEqual((record["placed_units"], record["draws"]), (14, 12))
        self.assertEqual(record["widget"], [416, 40])
        self.assertEqual(record["surface"], [480, 40])
        self.assertEqual(record["extent_16_16"], 16550784)
        xs = (0, 23, 41, 61, 86, 94, 108, 116, 139, 156, 177, 201, 210, 230)
        self.assertEqual(record["origins_16_16"], [[x << 16, 11 << 16] for x in xs])
        self.assertEqual(record["nonzero_pixels"], 2897)
        self.assertEqual(record["sha256_alpha"],
                         "e8f3c92ae2efe8e47dfb9ec9af17f4720bdbecc2059cfb04f2cd778b6b761725")

    def test_alphabet_including_implicit_midpoint_in_zero(self):
        with Path(os.environ["D3300_B_FIRMWARE"]).open("rb") as src:
            data = src.read(custom.SIZE + 1)
        samples = {
            "ABCDEFGHIJKL": "0122ccc1053e9001fc0e97ce4c37c01bfcc9050e14213b51e12eade426fd722b",
            "MNOPQRSTUVWX": "f8144ab6da243504da507da2a2618396b3d54f1d0dfc7e21e4eea4ba2c49e3de",
            "YZ0123456789-./ ": "ca4dba601a60b26b0dd6a81ab99a08ab1e5e932364952363d84fd3bbca46b6b5",
        }
        self.assertCountEqual("".join(samples), custom.ALPHABET)
        for text, expected in samples.items():
            with self.subTest(text=text):
                self.assertEqual(custom.verify(data, text)["sha256_alpha"], expected)

    def test_refusals_do_not_draw_or_emit_partial_results(self):
        for text, message in (("DEVO?", "unsupported character"), ("W" * 14, "416-pixel")):
            out, err = io.StringIO(), io.StringIO()
            with self.subTest(text=text), self.cli(text), patch.object(custom, "RasterFixture") as raster:
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), self.assertRaises(SystemExit) as exc:
                    custom.main()
                self.assertNotEqual(exc.exception.code, 0)
                self.assertIn(message, err.getvalue())
                self.assertEqual(out.getvalue(), "")
                raster.assert_not_called()
