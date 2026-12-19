"""Run without any firmware, camera, or optional libraries."""
import base64
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import zlib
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
            [(0, True, False, None), (1, True, True, CUSTOM),
             (1000, True, True, CUSTOM), (1001, True, True, NO_LENS)],
        )
        self.assertEqual([f["presented"] for f in result["frames"]], [False, True, True, True])
        self.assertEqual([f["since_first_info_ms"] for f in result["frames"]], [None, 0, 999, 1000])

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

    def test_cli_embeds_pixels_only_during_custom_caption(self):
        # A tiny marked corner-independent RGB input to isolate compositing; a
        # separate manual integration runs the real Khronos rendering executable.
        background, ink = bytes((225, 237, 240)), bytes((19, 42, 53))
        rgb = background * 241 + ink + background * (480 * 40 - 242)
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "caption.ppm"
            path.write_bytes(b"P6\n480 40\n255\n" + rgb)
            result = self.run_cli("--openvg-caption", str(path))
        svg = ET.fromstring(result)
        ns = {"s": "http://www.w3.org/2000/svg"}
        frames = svg.findall(".//s:g[@data-at-ms]", ns)
        images = [f.find("s:image", ns) for f in frames]
        self.assertEqual([v is not None for v in images], [False, True, True, False])
        href = "{http://www.w3.org/1999/xlink}href"
        self.assertEqual(images[1].get("aria-label"), CUSTOM)
        self.assertEqual(images[1].get(href), images[2].get(href))
        self.assertIn(NO_LENS, ET.tostring(frames[3], encoding="unicode"))

        png = base64.b64decode(images[1].get(href).split(",", 1)[1])
        self.assertEqual(png[:8], b"\x89PNG\r\n\x1a\n")
        size = int.from_bytes(png[33:37], "big")
        self.assertEqual(png[37:41], b"IDAT")
        scanlines = zlib.decompress(png[41:41 + size])
        self.assertEqual(b"".join(scanlines[i + 1:i + 1441]
                                  for i in range(0, len(scanlines), 1441)), rgb)

    def test_cli_rejects_bad_blank_and_incompatible_caption_inputs(self):
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "caption.ppm"
            for data in (b"not PPM", b"P6\n480 40\n255\n" + bytes((225, 237, 240)) * (480 * 40),
                         b"P6\n480 40\n255\n" + bytes((13, 36, 51)) * (480 * 40)):
                with self.subTest(length=len(data), background=data[13:16]):
                    path.write_bytes(data)
                    result = subprocess.run([sys.executable, SCRIPT, "--openvg-caption", path],
                                            capture_output=True)
                    self.assertEqual(result.returncode, 2)
                    self.assertEqual(result.stdout, b"")

            result = subprocess.run([sys.executable, SCRIPT, "--format", "json",
                                     "--openvg-caption", path], capture_output=True)
            self.assertEqual(result.returncode, 2)
            self.assertIn(b"only available for SVG", result.stderr)

    def test_stock_warning_is_present_at_first_info_without_invented_startup_time(self):
        svg = ET.fromstring(self.run_cli("--stock-reference"))
        ns = {"s": "http://www.w3.org/2000/svg"}
        before, first = svg.findall(".//s:g[@data-presented]", ns)
        self.assertEqual(before.get("data-presented"), "false")
        self.assertEqual(first.get("data-presented"), "true")
        first_labels = [n.text for n in first.findall("s:text", ns)]
        self.assertIn("Первый показ INFO", first_labels)
        self.assertIn(NO_LENS, first_labels)
        self.assertNotIn(CUSTOM, first_labels)
        self.assertFalse(any("мс" in t for t in first_labels))
        self.assertIn("по наблюдению владельца", ET.tostring(svg, encoding="unicode"))

    def test_only_strip_content_changes_on_same_info_screen(self):
        ns = {"s": "http://www.w3.org/2000/svg"}
        svg = ET.fromstring(self.run_cli())
        _, first, last_custom, restored = svg.findall(".//s:g[@data-presented]", ns)

        def content(parent):
            # Ignore each frame's two time/phase labels and the caption itself;
            # compare every screen element and the actual warning strip geometry.
            return [(n.tag, {k: v for k, v in n.attrib.items() if k != "id"}, n.text)
                    for n in list(parent)[2:-1]]

        self.assertEqual(content(first), content(last_custom))
        self.assertEqual(content(first), content(restored))
        self.assertEqual(first[-1].text, CUSTOM)
        self.assertEqual(restored[-1].text, NO_LENS)
        self.assertEqual(first[-1].get("x"), restored[-1].get("x"))

    def test_nonpresented_frames_neither_start_nor_repaint_info(self):
        frames = list(preview([
            Sample(0, True, True, presented=False),
            Sample(80, False, True),
            Sample(200, True, True),
            Sample(1199, True, True),
            Sample(1200, True, True, presented=False),
            Sample(1201, True, True),
        ]))
        self.assertEqual([f.screen_visible for f in frames], [False, False, True, True, True, True])
        self.assertEqual([f.caption for f in frames], [None, None, CUSTOM, CUSTOM, CUSTOM, NO_LENS])
        self.assertEqual([f.since_first_info_ms for f in frames], [None, None, 0, 999, 1000, 1001])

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
