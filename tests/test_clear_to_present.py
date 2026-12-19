"""Software-only checks of independent model execution and presentation."""
import json
from pathlib import Path
import subprocess
import sys
import unittest

TOOLS = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS))
from d3300_clear_to_present import ClearExecutor, DisplayConsumer, Snapshot

COLOR = bytes.fromhex("1a2b3cff")


class ClearToPresent(unittest.TestCase):
    def setUp(self):
        self.executor = ClearExecutor()
        self.target = self.executor.allocate(0, 2, 2, stride=10)
        self.display = DisplayConsumer(self.executor.read_completion, self.executor.read_surface)

    def clear(self, target=None, color=COLOR):
        ticket = self.executor.submit_clear(target or self.target, color)
        self.assertEqual(self.executor.execute_next(), ticket)
        return ticket

    def test_submit_does_not_change_buffer_or_create_completion(self):
        before = self.executor.read_surface(0)
        ticket = self.executor.submit_clear(self.target, COLOR)
        self.assertEqual(self.executor.read_surface(0), before)
        self.assertIsNone(self.executor.read_completion(ticket))
        with self.assertRaisesRegex(ValueError, "no executor completion"):
            self.display.present(ticket, self.target)
        self.assertIsNone(self.display.presented)
        self.assertEqual(self.executor.execute_next(), ticket)
        self.assertEqual(self.executor.read_completion(ticket).output.data,
                         (COLOR * 2 + b"\xA5\xA5") * 2)
        self.assertNotEqual(self.executor.read_surface(0).data, before.data)

    def test_consumer_presents_exact_completed_generation_and_visible_rows(self):
        other = self.executor.allocate(1, 2, 2, stride=10, seed=0xFF)
        ticket = self.clear()
        presented = self.display.present(ticket, self.target)
        self.assertEqual(presented.source.surface, self.target)
        self.assertEqual(presented.source, self.executor.read_completion(ticket).output)
        self.assertEqual(presented.pixels, COLOR * 4)
        self.assertEqual(self.executor.read_surface(other.slot).data, b"\xFF" * 20)

    def test_other_buffer_with_identical_pixels_is_rejected(self):
        other = self.executor.allocate(1, 2, 2, stride=10)
        ticket = self.clear()
        other_ticket = self.clear(other)
        self.assertEqual(self.executor.read_completion(ticket).output.data,
                         self.executor.read_completion(other_ticket).output.data)
        with self.assertRaisesRegex(ValueError, "different buffer"):
            self.display.present(ticket, other)
        self.assertIsNone(self.display.presented)

    def test_old_generation_rejected_even_when_reused_buffer_has_same_bytes(self):
        ticket = self.clear()
        reused = self.executor.allocate(0, 2, 2, stride=10)
        self.clear(reused)
        self.assertEqual(self.executor.read_completion(ticket).output.data,
                         self.executor.read_surface(0).data)
        with self.assertRaisesRegex(ValueError, "different surface generation"):
            self.display.present(ticket, reused)
        with self.assertRaisesRegex(ValueError, "no longer current"):
            self.display.present(ticket, self.target)

    def test_stale_ticket_cannot_replace_the_current_frame(self):
        old = self.clear()
        other = self.executor.allocate(1, 2, 2, stride=10)
        newer = self.clear(other)
        current = self.display.present(newer, other)
        for ticket, target in [(old, self.target), (newer, other)]:
            with self.subTest(ticket=ticket), self.assertRaisesRegex(ValueError, "stale"):
                self.display.present(ticket, target)
            self.assertEqual(self.display.presented, current)

    def test_same_id_and_generation_but_changed_readback_bytes_are_rejected(self):
        ticket = self.clear()

        def incorrect_readback(slot):
            actual = self.executor.read_surface(slot)
            return Snapshot(actual.surface, b"\x00" + actual.data[1:])

        display = DisplayConsumer(self.executor.read_completion, incorrect_readback)
        with self.assertRaisesRegex(ValueError, "bytes differ"):
            display.present(ticket, self.target)
        self.assertIsNone(display.presented)

    def test_stale_queued_clear_neither_writes_nor_completes(self):
        ticket = self.executor.submit_clear(self.target, COLOR)
        self.executor.allocate(0, 2, 2, stride=10, seed=0x55)
        before = self.executor.read_surface(0)
        with self.assertRaisesRegex(ValueError, "queued clear targets a stale"):
            self.executor.execute_next()
        self.assertEqual(self.executor.read_surface(0), before)
        self.assertIsNone(self.executor.read_completion(ticket))

    def test_cli_executes_end_to_end_and_keeps_scope_explicit(self):
        output = json.loads(subprocess.check_output(
            [sys.executable, TOOLS / "d3300_clear_to_present.py"], encoding="utf-8"
        ))
        self.assertEqual(output["source"], "synthetic_host_clear_rgba8")
        self.assertIs(output["physical_lcd_verified"], False)
        self.assertIs(output["completion_available_at_submit"], False)
        self.assertIs(output["bytes_unchanged_at_submit"], True)
        self.assertEqual(output["before"], "a5" * 20)
        self.assertEqual(output["after"], (COLOR.hex() * 2 + "a5a5") * 2)
        self.assertEqual(output["presented_visible_pixels"], COLOR.hex() * 4)


if __name__ == "__main__":
    unittest.main()
