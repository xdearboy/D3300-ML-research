"""CLI and input-validation coverage for the Kr switch bit-map exporter."""
import csv
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from tests.test_b_kr_transport import stock

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tools/d3300_kr_switch_map.py"


class SwitchMapCLI(unittest.TestCase):
    def test_rejects_unknown_file_before_output(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp, "not-firmware.bin")
            path.write_bytes(bytes(64))
            result = subprocess.run([sys.executable, str(SCRIPT), str(path), str(path)],
                                    capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)
        self.assertIn("expected decoded stock", result.stderr)
        self.assertEqual(result.stdout, "")

    def test_stock_export(self):
        stock("D3300_A_FIRMWARE", "a860_010101.bin")
        stock("D3300_FIRMWARE", "b860_102.bin")
        result = subprocess.run([sys.executable, str(SCRIPT), os.environ["D3300_A_FIRMWARE"],
                                 os.environ["D3300_FIRMWARE"]], check=True,
                                capture_output=True, text=True)
        rows = list(csv.DictReader(io.StringIO(result.stdout)))
        self.assertEqual(len(rows), 13)
        pairs = {(row["packet_byte"], row["packet_bit"]):
                 (row["a_ram"], row["a_bit"], row["b_event"]) for row in rows}
        self.assertEqual(len(pairs), 13)
        self.assertEqual(pairs["0", "7"], ("0xFFFF4862", "2", "0xC"))
        self.assertEqual(pairs["1", "6"], ("0xFFFF48C8", "4", "0x16"))
        self.assertEqual(pairs["1", "4"], ("0xFFFF48C8", "1", "0x17"))
        self.assertEqual(pairs["1", "2"], ("0xFFFF48C8", "2", "0x18"))
        self.assertEqual(pairs["2", "6"], ("0xFFFF48C8", "5", "0x19"))
        self.assertEqual(pairs["9", "3"], ("0xFFFF48C8", "7", "0xB"))


if __name__ == "__main__":
    unittest.main()
