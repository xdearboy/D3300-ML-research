"""Exact-stock instruction probe, guards, and independent optional engine."""

import importlib.util
import json
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from d3300_info_gui_queue import verify as verify_gui
from d3300_thumb_caption_probe import Memory, START, ProbeFault, probe, seed_loop, verify


class ProbeControls(unittest.TestCase):
    def test_rejects_unverified_input(self):
        with self.assertRaisesRegex(ValueError, "exact stock"):
            verify(b"wrong build")

    def test_memory_permissions(self):
        m = Memory()
        m.map(START, b"\0" * 8, "x")
        self.assertEqual(m.read(START, 2, START, "x"), 0)
        with self.assertRaisesRegex(ProbeFault, "undeclared r"):
            m.read(START, 2, START)
        with self.assertRaisesRegex(ProbeFault, "undeclared w"):
            m.write(START, 2, 0, START)
        with self.assertRaisesRegex(ProbeFault, "overlapping"):
            m.map(START + 6, b"\0" * 4, "r")


@unittest.skipUnless(os.environ.get("D3300_B_FIRMWARE"), "requires authorized C1.02 B artifact")
class StockProbeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.stock = Path(os.environ["D3300_B_FIRMWARE"]).read_bytes()

    def test_cpu_slice_and_independent_canned_vector(self):
        observed = verify(self.stock)
        expected = json.loads((ROOT / "reports/verified-thumb-caption.json").read_text())
        self.assertEqual(observed, expected)
        synthetic = probe(self.stock, bytes.fromhex("24 87 22"))
        self.assertEqual(synthetic["text"], "AЖ")
        self.assertEqual(synthetic["branch_taken"], {"PL": 1, "HI": 1})

    def test_clamps_execution_and_unmapped_access(self):
        with self.assertRaisesRegex(ProbeFault, "instruction/time cap"):
            seed_loop(self.stock, b"\x24").run(limit=1)
        cpu = seed_loop(self.stock, b"\x24")
        cpu.r[8] = 0xF1000000
        with self.assertRaisesRegex(ProbeFault, "undeclared r at 0xF1000000"):
            cpu.run()
        with self.assertRaisesRegex(ProbeFault, "undeclared r at 0x20000001"):
            probe(self.stock, b"\x80")

    def test_gui_queue_ledger(self):
        expected = json.loads((ROOT / "reports/verified-info-gui-queue.json").read_text())
        self.assertEqual(verify_gui(self.stock), expected)

    @unittest.skipUnless(importlib.util.find_spec("unicorn"), "optional independently authorized Unicorn wheel")
    def test_unicorn_independent_engine(self):
        from d3300_unicorn_caption_probe import verify as verify_unicorn

        output = verify_unicorn(self.stock)
        self.assertEqual([case["executed_instructions"] for case in output["cases"]], [204, 286])
        self.assertEqual(output["synthetic"]["text"], "AЖ")
        self.assertEqual(len(output["negative_controls"]), 3)

    @unittest.skipUnless(importlib.util.find_spec("unicorn"), "optional independently authorized Unicorn wheel")
    def test_unicorn_complete_lookup_and_cache(self):
        from d3300_unicorn_full_text import verify as verify_complete

        observed = verify_complete(self.stock)
        expected = json.loads((ROOT / "reports/verified-unicorn-full-text.json").read_text())
        self.assertEqual(observed, expected)
        self.assertEqual([row["instructions"] for row in observed["stock_cold"]], [309, 391])
        self.assertEqual([row["instructions"] for row in observed["stock_warm"]], [94, 94])
        self.assertTrue(all(row["decoder_loop_traversals"] == 0 for row in observed["stock_warm"]))

    @unittest.skipUnless(importlib.util.find_spec("unicorn"), "optional independently authorized Unicorn wheel")
    def test_unicorn_stock_hif_glyph_outlines(self):
        from d3300_unicorn_hif_glyph import verify as verify_glyphs

        observed = verify_glyphs(self.stock)
        expected = json.loads((ROOT / "reports/verified-unicorn-hif-glyph.json").read_text())
        self.assertEqual(observed, expected)
        self.assertEqual([row["points"] for row in observed["glyphs"]], [4, 6, 62, 42])
        self.assertEqual(observed["glyphs"][-1]["contour_ends"], [17, 41])
        self.assertEqual(len(observed["negative_controls"]), 3)

    @unittest.skipUnless(importlib.util.find_spec("unicorn"), "optional independently authorized Unicorn wheel")
    def test_unicorn_stock_hif_row_compositor(self):
        from d3300_unicorn_hif_glyph import check_layout
        from d3300_unicorn_hif_raster import row_proof

        expected = json.loads((ROOT / "reports/verified-unicorn-hif-row.json").read_text())
        self.assertEqual(row_proof(self.stock, check_layout(self.stock)), expected)

    @unittest.skipUnless(importlib.util.find_spec("unicorn"), "optional independently authorized Unicorn wheel")
    def test_unicorn_stock_lcd_driver_queue(self):
        from d3300_unicorn_display_queue import verify as verify_display

        expected = json.loads((ROOT / "reports/verified-unicorn-display-queue.json").read_text())
        self.assertEqual(verify_display(self.stock), expected)

    @unittest.skipUnless(importlib.util.find_spec("unicorn"), "optional independently authorized Unicorn wheel")
    def test_unicorn_stock_info_descriptor_first_action(self):
        from d3300_unicorn_info_descriptor import verify as verify_descriptor

        expected = json.loads((ROOT / "reports/verified-unicorn-info-descriptor.json").read_text())
        actual = verify_descriptor(self.stock)
        self.assertEqual(actual, expected)
        self.assertEqual([step["stopped_before"] for step in actual["first_dispatch"]],
                         ["0x903CBCC4", "0x100D4614", "0x100D4A10"])
        self.assertIn("0x103851CC", actual["no_registry_guard"])

    @unittest.skipUnless(importlib.util.find_spec("unicorn"), "optional independently authorized Unicorn wheel")
    def test_unicorn_stock_info_lcd_command(self):
        from d3300_unicorn_info_lcd_dispatch import verify as verify_dispatch

        expected = json.loads((ROOT / "reports/verified-unicorn-info-lcd-dispatch.json").read_text())
        actual = verify_dispatch(self.stock)
        self.assertEqual(actual, expected)
        self.assertEqual(actual["producer"]["command"], "0x20062A09")
        self.assertEqual(actual["producer"]["context"], actual["consumer"]["context"])
        self.assertFalse(actual["negative_controls"]["wrong_service"]["command_branch_seen"])

    @unittest.skipUnless(importlib.util.find_spec("unicorn"), "optional independently authorized Unicorn wheel")
    def test_unicorn_stock_info_gpu_source(self):
        from d3300_unicorn_info_gpu_source import verify as verify_source

        expected = json.loads((ROOT / "reports/verified-unicorn-info-gpu-source.json").read_text())
        actual = verify_source(self.stock)
        self.assertEqual(actual, expected)
        self.assertEqual((actual["mode"]["mode"], actual["owner"]["layer"], actual["owner"]["area_type"]), (4, 1, 3))
        self.assertEqual(actual["valid_source"]["source_word"], actual["query_cases"][1]["output"])
        self.assertEqual(actual["controls"]["empty_source"]["pending_flags"], "0x00000018")

    @unittest.skipUnless(importlib.util.find_spec("unicorn"), "optional independently authorized Unicorn wheel")
    def test_unicorn_stock_info_gpu_pool_metadata(self):
        from d3300_unicorn_info_gpu_pool import verify as verify_pool

        expected = json.loads((ROOT / "reports/verified-unicorn-info-gpu-pool.json").read_text())
        actual = verify_pool(self.stock)
        self.assertEqual(actual, expected)
        self.assertEqual(actual["info_pair"], actual["pool"]["expected_entries"][2:4])
        self.assertEqual([row["output"] for row in actual["query_outputs"]], actual["info_pair"])
        self.assertNotEqual(actual["negative_controls"]["different_device"]["pair"], actual["info_pair"])

    @unittest.skipUnless(importlib.util.find_spec("unicorn"), "optional independently authorized Unicorn wheel")
    def test_unicorn_stock_info_background(self):
        from d3300_unicorn_info_background import verify as verify_background

        expected = json.loads((ROOT / "reports/verified-info-background.json").read_text())
        actual = verify_background(self.stock)
        self.assertEqual(actual, expected)
        self.assertEqual(actual["rectangle_abi"]["center"], [320, 240])
        self.assertEqual(actual["graphics_state_abi"]["api_value"], 0)
        self.assertEqual(actual["negative_no_attachment"]["result"], "no color-transform request")

    @unittest.skipUnless(importlib.util.find_spec("unicorn"), "optional independently authorized Unicorn wheel")
    def test_unicorn_stock_info_rectangle_and_graphics_command(self):
        from d3300_unicorn_info_rectangle_path import verify as verify_rectangle

        expected = json.loads((ROOT / "reports/verified-info-rectangle-path.json").read_text())
        actual = verify_rectangle(self.stock)
        self.assertEqual(actual, expected)
        self.assertEqual(actual["primitive"]["segments"], [2, 6, 8, 6, 0])
        self.assertEqual(actual["negative_bad_handle"]["error"], "0x00001000")
        self.assertIn("PC=0x100C53F4", actual["device_boundary"]["fault"])

    @unittest.skipUnless(importlib.util.find_spec("unicorn"), "optional independently authorized Unicorn wheel")
    def test_unicorn_stock_gpu_submit(self):
        from d3300_unicorn_info_gpu_submit import verify as verify_submit

        expected = json.loads((ROOT / "reports/verified-info-gpu-submit.json").read_text())
        actual = verify_submit(self.stock)
        self.assertEqual(actual, expected)
        self.assertEqual(actual["allocation"]["words_per_slot"], 2048)
        self.assertEqual([row["next_slot"] for row in actual["submit"]], [1, 0])
        self.assertIn("at 0x100C53F4", actual["controls"]["busy"]["fault"])

    @unittest.skipUnless(importlib.util.find_spec("unicorn"), "optional independently authorized Unicorn wheel")
    def test_unicorn_stock_info_gpu_binding_and_flip(self):
        from d3300_unicorn_info_gpu_binding import verify as verify_binding

        expected = json.loads((ROOT / "reports/verified-info-gpu-binding.json").read_text())
        actual = verify_binding(self.stock)
        self.assertEqual(actual, expected)
        self.assertEqual(actual["ordinary_setup"]["bpp"], 32)
        for row in actual["runs"]:
            self.assertEqual(row["bind"]["geometry"], [640, 480, 2560, 32])
            self.assertEqual(row["bind"]["active_target"], row["flip"]["old_target_passed_to_source_query"]["output"])
            self.assertNotEqual(row["bind"]["active_target"], row["flip"]["new_target"])
        self.assertEqual(actual["controls"]["nonaligned_width"]["bind"]["geometry"], [641, 480, 2592, 32])

    @unittest.skipUnless(importlib.util.find_spec("unicorn"), "optional independently authorized Unicorn wheel")
    def test_unicorn_stock_info_gpu_flip_commands(self):
        from d3300_unicorn_info_gpu_flip import verify as verify_flip

        expected = json.loads((ROOT / "reports/verified-info-gpu-flip.json").read_text())
        actual = verify_flip(self.stock)
        self.assertEqual(actual, expected)
        self.assertEqual([row["synthetic_registers"]["0x54"] for row in actual["flips"]], [23, 23])
        self.assertEqual(actual["negative_clean_targets"]["synthetic_registers"]["0x54"], 7)
        self.assertTrue(actual["negative_busy"]["stopped_in_poll"])

    @unittest.skipUnless(importlib.util.find_spec("unicorn"), "optional independently authorized Unicorn wheel")
    def test_unicorn_stock_info_gpu_outline_packets(self):
        from d3300_unicorn_info_gpu_contour import verify as verify_outline

        expected = json.loads((ROOT / "reports/verified-info-gpu-contour.json").read_text())
        actual = verify_outline(self.stock)
        self.assertEqual(actual, expected)
        self.assertEqual(actual["ordinary"]["words"][2::5], ["0x80000004"] * 4)
        self.assertFalse(actual["controls"]["empty_path"]["words"])

    @unittest.skipUnless(importlib.util.find_spec("unicorn"), "optional independently authorized Unicorn wheel")
    def test_unicorn_stock_info_gpu_hardware_irq(self):
        from d3300_unicorn_info_gpu_irq import verify as verify_irq

        expected = json.loads((ROOT / "reports/verified-info-gpu-irq.json").read_text())
        actual = verify_irq(self.stock)
        self.assertEqual(actual, expected)
        self.assertEqual(actual["initialize"]["irq"], 159)
        self.assertEqual(actual["observed_submit_writes"]["0xA1100054"], 23)
        self.assertEqual(actual["matching_completion"]["signal_arguments"],
                         actual["hardware_wait"]["wait_arguments"][:2])
        self.assertFalse(actual["controls"]["no_status"]["would_signal"])

    @unittest.skipUnless(importlib.util.find_spec("unicorn"), "optional independently authorized Unicorn wheel")
    def test_unicorn_stock_info_gpu_command_pool(self):
        from d3300_unicorn_info_gpu_command_pool import verify as verify_command_pool

        expected = json.loads((ROOT / "reports/verified-info-gpu-command-pool.json").read_text())
        actual = verify_command_pool(self.stock)
        self.assertEqual(actual, expected)
        self.assertEqual(actual["allocation"]["allocations"], ["0x2DD00000", "0x2DD02000", "0x2DD04000"])
        self.assertEqual(actual["rectangle_packet_submission"]["submit"]["writes"],
                         {"0x50": "0x2DD00000", "0x54": 21})

    @unittest.skipUnless(importlib.util.find_spec("unicorn") and os.environ.get("D3300_VERIFY_HIF_FULL"),
                         "requires the upstream-fixed Unicorn native library")
    def test_unicorn_stock_hif_full_frame_raster(self):
        from d3300_unicorn_hif_glyph import check_layout
        from d3300_unicorn_hif_raster import frame_proof

        expected = json.loads((ROOT / "reports/verified-unicorn-hif-raster.json").read_text())
        self.assertEqual(frame_proof(self.stock, check_layout(self.stock)), expected)

    @unittest.skipUnless(importlib.util.find_spec("unicorn") and os.environ.get("D3300_VERIFY_HIF_FULL"),
                         "requires the upstream-fixed Unicorn native library")
    def test_unicorn_stock_lens_caption_glyphs(self):
        from d3300_unicorn_lens_caption_raster import verify as verify_caption

        expected = json.loads((ROOT / "reports/verified-lens-caption-raster.json").read_text())
        actual = verify_caption(self.stock)
        self.assertEqual(actual, expected)
        self.assertEqual(len(actual["bitmaps"]), 24)
        self.assertEqual(sum(row["whitespace_occurrences"] for row in actual["messages"]), 4)

    @unittest.skipUnless(importlib.util.find_spec("unicorn"), "optional independently authorized Unicorn wheel")
    def test_unicorn_stock_info_base_scene(self):
        from d3300_unicorn_info_base_scene import verify as verify_scene

        expected = json.loads((ROOT / "reports/verified-info-base-scene.json").read_text())
        actual = verify_scene(self.stock)
        self.assertEqual(actual, expected)
        self.assertEqual(len(actual["scenes"]), 6)
        self.assertEqual(len(actual["selector"]["cases"]), 6)
        self.assertEqual(sum(len(case["replays"]) for case in actual["selector"]["cases"]), 18)

    @unittest.skipUnless(importlib.util.find_spec("unicorn"), "optional independently authorized Unicorn wheel")
    def test_unicorn_stock_info_lens_writer(self):
        from d3300_unicorn_info_lens_writer import verify as verify_writer

        expected = json.loads((ROOT / "reports/verified-info-lens-writer.json").read_text())
        actual = verify_writer(self.stock)
        self.assertEqual(actual, expected)
        self.assertEqual([row["instructions"] for row in actual["positives"]], [454, 536])
        self.assertEqual([row["text"] for row in actual["controls"]], [None, None, None])

    @unittest.skipUnless(importlib.util.find_spec("unicorn"), "optional independently authorized Unicorn wheel")
    def test_unicorn_stock_info_lens_widget(self):
        from d3300_unicorn_info_lens_widget import verify as verify_widget

        expected = json.loads((ROOT / "reports/verified-info-lens-widget.json").read_text())
        actual = verify_widget(self.stock)
        self.assertEqual(actual, expected)
        self.assertEqual([row["native_byte_loop_visits"] for row in actual["positive"]], [34, 46])
        self.assertEqual([row["result"] for row in actual["negative"]], ["wrong-widget", "allocation-failure"])

    @unittest.skipUnless(importlib.util.find_spec("unicorn"), "optional independently authorized Unicorn wheel")
    def test_unicorn_stock_info_lens_layout(self):
        from d3300_unicorn_info_lens_layout import verify as verify_layout

        expected = json.loads((ROOT / "reports/verified-info-lens-layout.json").read_text())
        actual = verify_layout(self.stock)
        self.assertEqual(actual, expected)
        self.assertEqual(actual["warning"]["reader_consumed"], 128)
        self.assertFalse(actual["warning"]["reader_overflow"])
        self.assertTrue(actual["truncated_control"]["reader_overflow"])
        self.assertEqual(actual["text_in_parsed_widget"]["native_byte_loop_visits"], 46)

    @unittest.skipUnless(importlib.util.find_spec("unicorn"), "optional independently authorized Unicorn wheel")
    def test_unicorn_stock_info_lens_position(self):
        from d3300_unicorn_info_lens_position import verify as verify_position

        expected = json.loads((ROOT / "reports/verified-info-lens-position.json").read_text())
        actual = verify_position(self.stock)
        self.assertEqual(actual, expected)
        self.assertEqual(actual["row44"]["requested_x"], actual["screen_space"]["output"][0])
        self.assertEqual(actual["wrong_parent_control"]["output"], actual["local_space"]["output"])
        self.assertNotEqual(actual["different_position_control"]["output"], actual["local_space"]["output"])

    @unittest.skipUnless(importlib.util.find_spec("unicorn"), "optional independently authorized Unicorn wheel")
    def test_unicorn_stock_info_lens_font(self):
        from d3300_unicorn_info_lens_font import verify as verify_font

        expected = json.loads((ROOT / "reports/verified-info-lens-font.json").read_text())
        actual = verify_font(self.stock)
        self.assertEqual(actual, expected)
        self.assertEqual([row["font_selection"]["preserved_utf16_bytes"] for row in actual["cases"]], [34, 46])
        self.assertEqual({row["font_selection"]["hif"]["rom"] for row in actual["cases"]}, {"0x905B8470"})

    @unittest.skipUnless(importlib.util.find_spec("unicorn"), "optional independently authorized Unicorn wheel")
    def test_unicorn_stock_info_lens_scale(self):
        from d3300_unicorn_info_lens_scale import verify as verify_scale

        expected = json.loads((ROOT / "reports/verified-info-lens-scale.json").read_text())
        actual = verify_scale(self.stock)
        self.assertEqual(actual, expected)
        self.assertEqual(actual["stock"]["scale_16_16"], [27 * 65536, 36 * 65536])
        self.assertEqual(actual["percent_control"]["scale_16_16"], [1415577, 45 * 65536])

    @unittest.skipUnless(importlib.util.find_spec("unicorn"), "optional independently authorized Unicorn wheel")
    def test_unicorn_stock_info_lens_line(self):
        from d3300_unicorn_info_lens_line import verify as verify_line

        expected = json.loads((ROOT / "reports/verified-info-lens-line.json").read_text())
        preview = os.environ.get("D3300_VERIFY_HIF_FULL") == "1"
        if not preview:
            for row in expected["captions"]:
                del row["host_preview"]
        actual = verify_line(self.stock, preview=preview)
        self.assertEqual(actual, expected)
        self.assertEqual(actual["stock_widget_box"], [106, 430, 416, 40])
        self.assertEqual([row["fit"][0]["units"] for row in actual["captions"]], [17, 23])
        self.assertEqual([row["fit"][1]["remaining"] for row in actual["captions"]], [3, 11])

    @unittest.skipUnless(importlib.util.find_spec("unicorn"), "optional independently authorized Unicorn wheel")
    def test_unicorn_stock_info_lens_align(self):
        from d3300_unicorn_info_lens_align import verify as verify_align

        expected = json.loads((ROOT / "reports/verified-info-lens-align.json").read_text())
        actual = verify_align(self.stock)
        self.assertEqual(actual, expected)
        self.assertEqual([x["native"]["glyph_origins_16_16"][0] for x in actual["cases"]], [[0, 11<<16]]*2)
        self.assertEqual([x["center_control"]["glyph_origins_16_16"][0][0] for x in actual["cases"]],
                         [105<<16, 35<<16])

    @unittest.skipUnless(importlib.util.find_spec("unicorn") and os.getenv("D3300_VERIFY_HIF_FULL") == "1",
                         "requires the locally built ARM/VFP Unicorn engine")
    def test_unicorn_stock_info_lens_draw(self):
        from d3300_unicorn_info_lens_draw import verify as verify_draw

        actual = verify_draw(self.stock)
        expected = json.loads((ROOT / "reports/verified-info-lens-draw.json").read_text())
        self.assertEqual(actual, expected)
        image = actual["stock_image"]
        self.assertEqual(len(image["queued_words"]), 59)
        self.assertEqual(image["ram"], "0x2DD06000")
        self.assertNotEqual(image["ram"], actual["target"])
        self.assertEqual(image["independent_captured_submission"]["unmodeled_status"], "0xA1100020")
        self.assertEqual(actual["first_glyph_route"]["text_unit"], 0x041E)
        self.assertFalse(actual["limits"]["pixels_produced"])


if __name__ == "__main__":
    unittest.main()
