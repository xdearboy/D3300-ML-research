"""Run without any firmware, camera, or optional libraries."""
import json
from pathlib import Path
import subprocess
import sys
import unittest
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tools/d3300_startup_preview.py"
sys.path.insert(0, str(SCRIPT.parent))
from d3300_startup_preview import CUSTOM, NO_LENS, Sample, preview


class StartupPreview(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.check_output([sys.executable, SCRIPT, *args], encoding="utf-8")

    def test_cli_json_has_exact_half_open_startup_window(self):
        result = json.loads(self.run_cli("--format", "json"))
        self.assertIs(result["synthetic"], True)
        self.assertEqual(result["hold_ms"], 1000)
        self.assertEqual(
            [(f["at_ms"], f["accepted"], f["screen_visible"], f["caption"])
             for f in result["frames"]],
            [(80, False, False, None), (125, True, True, CUSTOM),
             (1124, True, True, CUSTOM), (1125, True, True, NO_LENS)],
        )

    def test_cli_svg_contains_visible_caption_and_is_repeatable(self):
        first = self.run_cli()
        self.assertEqual(first, self.run_cli("--format", "svg"))
        root = ET.fromstring(first)
        ns = {"s": "http://www.w3.org/2000/svg"}
        frames = root.findall(".//s:g[@data-at-ms]", ns)
        self.assertEqual(len(frames), 4)
        captions = [[t.text for t in frame.findall("s:text", ns)
                     if t.text in (CUSTOM, NO_LENS)] for frame in frames]
        self.assertEqual(captions, [[], [CUSTOM], [CUSTOM], [NO_LENS]])

    def test_rejected_frame_cannot_change_visible_state(self):
        frames = list(preview([Sample(3, True, True), Sample(1003, False, True),
                               Sample(1004, True, True)]))
        self.assertEqual([frame.caption for frame in frames], [CUSTOM, CUSTOM, NO_LENS])

    def test_lens_status_is_sampled_from_latest_accepted_frame(self):
        frames = list(preview([Sample(3, True, True), Sample(1003, True, False),
                               Sample(1004, True, True), Sample(1005, True, False)]))
        self.assertEqual([frame.caption for frame in frames], [CUSTOM, None, NO_LENS, None])

    def test_never_accepted_never_starts_preview_clock(self):
        frames = list(preview([Sample(0, False, True), Sample(2100, False, True)]))
        self.assertTrue(all(not frame.screen_visible and frame.caption is None for frame in frames))

    def test_rejects_nonmonotonic_and_negative_sample_times(self):
        for samples in ([Sample(-1, True, True)], [Sample(1, True, True), Sample(1, True, True)]):
            with self.subTest(samples=samples), self.assertRaises(ValueError):
                list(preview(samples))


if __name__ == "__main__":
    unittest.main()
