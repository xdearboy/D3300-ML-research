"""One-second host policy feeding a persistent INFO warning widget, never a camera."""
import importlib.util
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from d3300_unicorn_info_group import publish_group
from d3300_unicorn_info_strip import ADJACENT, EMPTY, LENS_ABSENT, SIZE, ProbeFault, Replay, verify
from d3300_unicorn_info_strip_dispatch import TEMPLATES, dispatch
from tests.test_b_info_lens_status import NONE, decode_snapshot, query, sample, scan

TEXT = "DEVO / D3VO.RU"


class Refusals(unittest.TestCase):
    def test_bad_text_and_image_rejected_before_cpu_setup(self):
        for text in ("", " ", " DEVO", "a", "D\0", "D"*25, "Д"):
            with self.subTest(text=text), self.assertRaises(ProbeFault):
                verify(b"", text)
        with self.assertRaisesRegex(ValueError, "exact stock"):
            verify(b"", TEXT)


@unittest.skipUnless(os.environ.get("D3300_B_FIRMWARE") and importlib.util.find_spec("unicorn"),
                     "requires authorized C1.02 B artifact and Unicorn")
class NativeStrip(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.firmware = os.environ["D3300_B_FIRMWARE"]
        with Path(cls.firmware).open("rb") as stream:
            cls.data = stream.read(SIZE+1)

    def cli(self, *args):
        return subprocess.run([sys.executable, "-B", str(ROOT / "tools/d3300_unicorn_info_strip.py"),
                               self.firmware, *args], capture_output=True, encoding="utf-8", timeout=30)

    def test_cli_deadline_and_visible_warning(self):
        cli = self.cli(TEXT)
        self.assertEqual(cli.returncode, 0, cli.stderr)
        output = json.loads(cli.stdout)
        self.assertEqual((output["id"], output["box"]), (158, [106, 430, 416, 40]))
        start, held, end = output["frames"]
        self.assertEqual([(f["ms"], f["text"]) for f in (start, held, end)],
                         [(0, TEXT), (999, TEXT), (1000, "Объектив не присоединен")])
        self.assertNotIn("widget", held)
        for frame, units, extent, released in ((start, 14, 16550784, False), (end, 23, 25939872, True)):
            update, draw = frame["widget"], frame["draw"]
            self.assertEqual((update["bytes"], update["dirty"], update["visible"], update["release_requested"]),
                             (units*2, True, True, released))
            self.assertEqual((draw["placed"], draw["extent_16_16"], draw["operation"], draw["surface_type"]),
                             (units, extent, 1, 5))
            self.assertEqual(draw["first_glyph"]["text_unit"], ord(frame["text"][0]))
            self.assertEqual(draw["first_glyph"]["openvg_entry"]["rom"], "0x915CFC66")

    def test_first_accepted_info_is_custom_even_after_backpressure(self):
        run = Replay(self.data, "D3VO.RU")
        accepted = []
        attempted = []

        def sink(frame):
            # A changed text must already have been laid out by the native
            # renderer, not inferred from the host's input payload.
            if "draw" in frame:
                self.assertEqual(frame["draw"]["text"], frame["text"])
            attempted.append((frame["ms"], frame["text"]))
            if frame["ms"] == 80:
                return False
            accepted.append((frame["ms"], frame["text"]))
            return True

        self.assertIsNone(run.frame(80, LENS_ABSENT, present=sink))
        self.assertIsNone(run.last)
        self.assertEqual(run.strip.content, b"")
        self.assertIsNone(run.timer.text_at(1, 80))
        first = run.frame(125, LENS_ABSENT, present=sink)
        self.assertFalse(first["widget"]["release_requested"])
        self.assertEqual(first["draw"]["placed"], 7)
        run.frame(1124, LENS_ABSENT, present=sink)
        run.frame(1125, LENS_ABSENT, present=sink)
        self.assertEqual(attempted[0], (80, "D3VO.RU"))
        self.assertEqual(accepted, [(125, "D3VO.RU"), (1124, "D3VO.RU"),
                                    (1125, "Объектив не присоединен")])

    def test_cli_hide_and_no_partial_output(self):
        cli = self.cli("D3VO", "--restore", "blank")
        self.assertEqual(cli.returncode, 0, cli.stderr)
        _, held, end = json.loads(cli.stdout)["frames"]
        self.assertEqual((held["text"], held["stock_resource"]), ("D3VO", None))
        self.assertIsNone(end["text"])
        self.assertNotIn("draw", end)
        self.assertEqual((end["widget"]["visible"], end["widget"]["bytes"], end["widget"]["release_requested"]),
                         (False, 8, False))
        self.assertEqual(end["widget"]["route"]["hide_calls"], 2)
        bad = self.cli("W"*14)
        self.assertNotEqual(bad.returncode, 0)
        self.assertEqual(bad.stdout, "")
        self.assertIn("416-pixel", bad.stderr)

    def test_current_bank_not_stale_text_and_empty_case(self):
        data = self.data
        raw = sample(2)
        normalized, status = decode_snapshot(data, raw)
        self.assertEqual(status, 0xF0000000)
        bank = publish_group(data, normalized, snapshot=raw)
        index, _ = scan(data, bank)
        candidate = query(data, index)
        empty = query(data, NONE, prior=candidate)
        self.assertEqual((index, candidate, empty), (34, LENS_ABSENT, EMPTY))
        run = Replay(data, TEXT)
        self.assertEqual(run.frame(75, empty, bank=bank)["text"], TEXT)
        warning = run.frame(1075, candidate, bank=bank)
        self.assertEqual((warning["formatter_steps"], warning["stock_resource"], warning["text"]),
                         (860, 150, "Объектив не присоединен"))
        self.assertEqual(run.frame(1076, empty, bank=bank)["mode"], "blank")
        restored = run.frame(1077, candidate, bank=bank)
        self.assertEqual((restored["mode"], restored["widget"]["release_requested"]), ("warning", True))

    def test_all_six_native_dispatch_tables(self):
        run = Replay(self.data, TEXT)
        run.frame(0, LENS_ABSENT)
        strip = run.strip
        for template in TEMPLATES:
            for cmd, slot, hides in ((0x03000005, 1, 0), (0x00800000, 12, 2)):
                with self.subTest(template=template, command=cmd):
                    widget, route = dispatch(self.data, cmd, strip.widget, strip.parent, strip.owner,
                                             template=template)
                    self.assertEqual((route["slot"], route["hide_calls"]), (slot, hides))
                    self.assertEqual(widget[112], int(not hides))
                    self.assertEqual(widget[220:228], strip.widget[220:228])


    def test_another_warning_preempts_and_no_retrigger(self):
        run = Replay(self.data, TEXT)
        self.assertEqual(run.frame(10, LENS_ABSENT)["text"], TEXT)
        warning = run.frame(30, ADJACENT)
        self.assertEqual((warning["mode"], warning["stock_resource"], warning["draw"]["placed"]),
                         ("warning", 154, 28))
        self.assertEqual(run.frame(50, EMPTY)["mode"], "blank")

    def test_closed_property_cannot_start_overlay(self):
        raw = bytearray(sample(2))
        raw[0] = 2
        normalized, status = decode_snapshot(self.data, raw)
        self.assertEqual(status, 0xF0000000)
        bank = publish_group(self.data, normalized, snapshot=raw)
        denied = Replay(self.data, TEXT).frame(100, LENS_ABSENT, bank=bank)
        self.assertEqual((denied["mode"], denied["text"]), ("blank", None))
