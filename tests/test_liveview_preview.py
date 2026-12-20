"""CLI-level checks using only synthetic Netpbm frames."""
import pathlib
import subprocess
import unittest


PREVIEW = pathlib.Path(__file__).resolve().parents[1] / "build" / "d3300_liveview_preview"


def preview(pgm, *args):
    return subprocess.run([PREVIEW, *args], input=pgm, capture_output=True, timeout=5)


class LiveViewPreviewTest(unittest.TestCase):
    def test_baseline_preserves_raster_and_stride(self):
        # The raster begins with whitespace and '#': both are pixels, not header.
        source = b"P5\n# comment\n3 2\n255\n" + bytes([10, 35, 255, 0, 32, 127])
        result = preview(source, "--no-overlays")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, b"P6\n3 2\n255\n" + b"".join(bytes([v]) * 3 for v in source[-6:]))

    def test_overlays_on_known_pixels(self):
        w, h = 161, 81
        luma = bytes(255 if x >= 80 else 30 for _ in range(h) for x in range(w))
        result = preview(f"P5\n{w} {h}\n255\n".encode() + luma)
        self.assertEqual(result.returncode, 0, result.stderr)
        header = f"P6\n{w} {h}\n255\n".encode()
        self.assertTrue(result.stdout.startswith(header))
        pixels = result.stdout[len(header):]
        self.assertEqual(len(pixels), w * h * 3)

        def at(x, y):
            start = (y * w + x) * 3
            return pixels[start:start + 3]

        self.assertEqual(at(10, 1), bytes([30, 30, 30]))   # unchanged
        self.assertEqual(at(79, 1), bytes([0, 255, 102])) # peaking
        self.assertEqual(at(90, 1), bytes([255, 51, 51])) # zebra
        self.assertEqual(at(21, 13), bytes([62, 62, 85])) # histogram border

    def test_rejects_bad_headers_and_rasters(self):
        for pgm in (b"P2\n1 1\n255\n0", b"P5\n4097 1\n255\n",
                    b"P5\n1 0\n255\n", b"P5\n1 1\n65535\n\x00\x00",
                    b"P5\n1 1\n255\n", b"P5\n1 1\n255\n\x00\x00"):
            with self.subTest(pgm=pgm):
                result = preview(pgm)
                self.assertEqual(result.returncode, 1)
                self.assertEqual(result.stdout, b"")

    def test_rejects_unknown_argument(self):
        self.assertEqual(preview(b"", "--unknown").returncode, 2)


if __name__ == "__main__":
    unittest.main()
