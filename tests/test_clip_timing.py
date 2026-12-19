"""Synthetic ffprobe-style inputs. No camera, footage, or ffmpeg required."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "tools/d3300_clip_timing.py"
CLOCK = ["10.000", "10.033", "10.105", "10.121", "10.180", "10.212", "10.300"]


def mark(before, after):
    return {"before": before, "after": after}


def ffprobe(timestamps):
    return {"frames": [{"best_effort_timestamp_time": t} for t in timestamps]}


class ClipTimingCLI(unittest.TestCase):
    def cli(self, document, marks, *, raw_marks=None):
        with tempfile.TemporaryDirectory() as work:
            timestamps = Path(work) / "timestamps.json"
            events = Path(work) / "marks.json"
            timestamps.write_text(json.dumps(document), encoding="utf-8")
            events.write_text(json.dumps(marks) if raw_marks is None else raw_marks,
                              encoding="utf-8")
            return subprocess.run([sys.executable, SCRIPT, timestamps, events],
                                  capture_output=True, encoding="utf-8", check=False)

    def summarized(self, document, marks):
        run = self.cli(document, marks)
        self.assertEqual(run.returncode, 0, run.stderr)
        return json.loads(run.stdout)

    def rejected(self, run, message):
        self.assertEqual(run.returncode, 2, run.stdout)
        self.assertEqual(run.stdout, "")
        self.assertIn(message, run.stderr)

    def test_variable_frame_rate_and_all_events(self):
        result = self.summarized(ffprobe(CLOCK), {
            "on": mark(1, 2), "glow": mark(2, 3), "image": mark(3, 4),
            "info": mark(4, 5), "warning": mark(5, 6),
        })
        self.assertEqual(result["on"]["clip_ms"], ["33", "105"])
        self.assertEqual(result["units"], "ms")
        self.assertEqual(result["clip_zero"], "first_frame")
        events = result["events"]
        self.assertEqual(events["glow"]["from_visible_on_ms"], ["0", "88"])
        self.assertEqual(events["glow"]["order_vs_on"], "unresolved")
        self.assertEqual(events["image"]["from_visible_on_ms"], ["16", "147"])
        self.assertEqual(events["info"]["from_visible_on_ms"], ["75", "179"])
        self.assertEqual(events["warning"]["from_visible_on_ms"], ["107", "267"])
        self.assertEqual(events["warning"]["order_vs_on"], "after")

    def test_missing_event_stays_unknown_and_negative_intervals_survive(self):
        result = self.summarized(ffprobe(CLOCK), {
            "on": mark(4, 5), "glow": mark(0, 1), "info": None,
        })
        events = result["events"]
        self.assertIsNone(events["info"])
        self.assertIsNone(events["warning"])
        self.assertEqual(events["glow"]["from_visible_on_ms"], ["-212", "-147"])
        self.assertEqual(events["glow"]["order_vs_on"], "before")

    def test_fractional_milliseconds_and_negative_source_pts_are_exact(self):
        result = self.summarized(ffprobe(["-1.000010", "-0.989980", "-0.976444"]), {
            "on": mark(0, 1), "warning": mark(1, 2),
        })
        self.assertEqual(result["on"]["clip_ms"], ["0", "10.03"])
        self.assertEqual(result["events"]["warning"]["from_visible_on_ms"], ["0", "23.566"])

    def test_tied_pts_invalid_only_as_both_ends_of_a_marker(self):
        document = ffprobe(["0.0", "0.0", "0.080"])
        result = self.summarized(document, {"on": mark(1, 2)})
        self.assertEqual(result["on"]["clip_ms"], ["0", "80"])
        self.rejected(self.cli(document, {"on": mark(0, 1)}), "timestamps tie")

    def test_rejects_bad_indexes_and_ambiguous_marker_json(self):
        for invalid in [mark(-1, 1), mark(1, 1), mark(2, 1), mark(False, 1), mark(0, 7)]:
            with self.subTest(invalid=invalid):
                self.rejected(self.cli(ffprobe(CLOCK), {"on": invalid}), "on: require")
        self.rejected(self.cli(ffprobe(CLOCK), {"glow": None}), "on: expected")
        self.rejected(self.cli(ffprobe(CLOCK), {"on": mark(0, 1), "InfO": None}),
                      "unknown fields: InfO")
        self.rejected(self.cli(ffprobe(CLOCK), {}, raw_marks='{"on":0,"on":1}'),
                      "duplicate JSON key: on")

    def test_never_fills_in_missing_or_reversed_timestamps(self):
        for document, error in [
            (ffprobe(["0", "N/A"]), "frame 1: missing"),
            ({"frames": [{"best_effort_timestamp_time": "0"}, {}]}, "frame 1: missing"),
            (ffprobe(["0", "-1"]), "frame 1: timestamps are not in presentation order"),
        ]:
            with self.subTest(document=document):
                self.rejected(self.cli(document, {"on": mark(0, 1)}), error)


if __name__ == "__main__":
    unittest.main()
