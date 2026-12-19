"""Synthetic event tests; no camera or firmware is used."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "tools/d3300_present_replay.py"
CUSTOM = "D3VO.RU"
WARNING = "Объектив не присоединен"


def step(kind, at, frame, **fields):
    return {"kind": kind, "at_ms": at, "frame": frame, **fields}


def to_latch(frame, start, caption):
    return [
        step("queued", start, frame, caption=caption),
        step("accepted", start + 1, frame),
        step("rendered", start + 2, frame),
        step("latched", start + 3, frame),
    ]


class PresentReplayCLI(unittest.TestCase):
    def run_trace(self, events, *args, source="synthetic"):
        with tempfile.TemporaryDirectory() as work:
            trace = Path(work) / "trace.json"
            trace.write_text(json.dumps({"source": source, "events": events}), encoding="utf-8")
            return subprocess.run([sys.executable, SCRIPT, trace, *args],
                                  capture_output=True, encoding="utf-8", check=False)

    def summarized(self, events, *args):
        run = self.run_trace(events, *args)
        self.assertEqual(run.returncode, 0, run.stderr)
        result = json.loads(run.stdout)
        self.assertIs(result["physical_lcd_verified"], False)
        return result

    def rejected(self, run, message):
        self.assertEqual(run.returncode, 2, run.stdout)
        self.assertFalse(run.stdout)
        self.assertIn(message, run.stderr)

    def test_queue_acceptance_render_and_latch_do_not_prove_presentation(self):
        for size in range(1, 5):
            with self.subTest(events=size):
                events = to_latch(1, 10, CUSTOM)[:size]
                result = self.summarized(events)
                self.assertIsNone(result["first_model_presented"])
                self.assertIsNone(result["current_model_presented"])
                if size >= 2:
                    self.assertEqual(result["first_accepted"], {"frame": 1, "at_ms": 11})
                self.rejected(self.run_trace(events, "--expect-first-caption", CUSTOM),
                              "no synthetic presentation was observed")

    def test_only_exact_present_event_changes_visible_caption(self):
        events = to_latch(1, 10, CUSTOM) + [step("presented", 19, 1, caption=CUSTOM)]
        events += to_latch(2, 1020, WARNING)  # No timer changes visible text by itself.
        self.assertEqual(self.summarized(events, "--expect-first-caption", CUSTOM)
                         ["current_model_presented"]["caption"], CUSTOM)
        result = self.summarized(events + [step("presented", 1800, 2, caption=WARNING)])
        self.assertEqual(result["first_accepted"], {"frame": 1, "at_ms": 11})
        self.assertEqual(result["first_model_presented"],
                         {"frame": 1, "at_ms": 19, "caption": CUSTOM})
        self.assertEqual(result["current_model_presented"],
                         {"frame": 2, "at_ms": 1800, "caption": WARNING})

    def test_first_accepted_can_be_dropped_and_never_appear(self):
        events = to_latch(1, 10, CUSTOM) + [step("dropped", 15, 1)]
        events += to_latch(2, 20, WARNING) + [step("presented", 25, 2, caption=WARNING)]
        result = self.summarized(events, "--expect-first-caption", WARNING)
        self.assertEqual(result["first_accepted"]["frame"], 1)
        self.assertEqual(result["first_model_presented"]["frame"], 2)
        self.rejected(self.run_trace(events, "--expect-first-caption", CUSTOM),
                      "first observed presentation did not have the expected caption")

    def test_rejects_mismatched_captions_and_missing_presentation_chain(self):
        start = to_latch(1, 10, CUSTOM)
        for different in ("D3VO.RU ", "d3vo.ru", WARNING, None):
            with self.subTest(caption=different):
                self.rejected(self.run_trace(start + [step("presented", 20, 1, caption=different)]),
                              "caption differs")
        self.rejected(self.run_trace(start[:-1] + [step("presented", 20, 1, caption=CUSTOM)]),
                      "requires the same frame in state latched")

    def test_rejects_late_stale_presentation_and_id_reuse(self):
        events = to_latch(1, 10, CUSTOM) + to_latch(2, 20, WARNING)
        events += [step("presented", 25, 2, caption=WARNING)]
        self.rejected(self.run_trace(events + [step("presented", 26, 1, caption=CUSTOM)]),
                      "stale frame")
        self.rejected(self.run_trace(events + [step("queued", 26, 2, caption=CUSTOM)]),
                      "IDs cannot be recycled")

    def test_no_caption_is_distinct_from_no_presentation(self):
        events = to_latch(1, 10, None) + [step("presented", 19, 1, caption=None)]
        result = self.summarized(events)
        self.assertEqual(result["first_model_presented"], {"frame": 1, "at_ms": 19, "caption": None})

    def test_non_synthetic_trace_is_rejected(self):
        self.rejected(self.run_trace([], source="hardware"), "expected a synthetic trace")


if __name__ == "__main__":
    unittest.main()
