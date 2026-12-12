import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from PIL import Image, ImageCms, ImageOps

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tools" / "d3300_film_preview.py"
LUT_TOOL = ROOT / "build" / "d3300_film_curve_demo"


class FilmPreviewCLI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lut = list(map(int, subprocess.check_output([LUT_TOOL, "--lut-u8"]).split()))

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def cli(self, *args):
        return subprocess.run(
            [sys.executable, SCRIPT, *args], cwd=self.root, capture_output=True, text=True,
        )

    def rendered(self, *args):
        run = self.cli(*args)
        self.assertEqual(run.returncode, 0, run.stderr)
        path = Path(run.stdout.strip())
        self.assertEqual(path.name, "before-after.png")
        self.assertTrue(path.is_file())
        return path.parent

    def test_exact_lut_is_monotone(self):
        self.assertEqual(len(self.lut), 256)
        self.assertEqual(self.lut, sorted(self.lut))
        self.assertEqual([self.lut[x] for x in (0, 64, 128, 192, 255)], [6, 57, 128, 204, 255])

    def test_synthetic_exact_curve_and_repeatable_png(self):
        first = self.rendered("--demo", "-o", self.root / "fixture")
        other = self.rendered("--demo", "-o", self.root / "repeated")
        for file in ("before.png", "after.png", "before-after.png"):
            self.assertEqual((first / file).read_bytes(), (other / file).read_bytes())
        with Image.open(first / "before.png") as before, Image.open(first / "after.png") as after:
            self.assertEqual(before.size, (768, 384))
            self.assertEqual(after.size, before.size)
            self.assertEqual(after.info["srgb"], 0)
            for x, v in enumerate(self.lut):
                self.assertEqual(after.getpixel((x * 3, 10)), (v, v, v))
            colored = before.getpixel((142, 270))
            self.assertGreater(len(set(colored)), 1)
            self.assertEqual(after.getpixel((142, 270)), tuple(self.lut[v] for v in colored))

    def test_png_rgb_pixel_identity_before_and_no_clobber(self):
        source = self.root / "source image.png"
        Image.new("RGB", (192, 64), (64, 192, 0)).save(source)
        original = hashlib.sha256(source.read_bytes()).digest()
        out = self.rendered(source, "-o", self.root / "exports")
        with Image.open(out / "after.png") as after:
            self.assertEqual(after.size, (192, 64))
            self.assertEqual(after.getpixel((1, 1)), (57, 204, 6))
        with Image.open(out / "before-after.png") as preview:
            self.assertEqual(preview.getpixel((20, 43)), (64, 192, 0))
            self.assertEqual(preview.getpixel((232, 43)), (57, 204, 6))
        original_after = (out / "after.png").read_bytes()
        for destination in (source, out):
            run = self.cli(source, "-o", destination)
            self.assertNotEqual(run.returncode, 0)
            self.assertIn("Output already exists", run.stderr)
        alias = self.root / "alias"
        alias.symlink_to(source)
        self.assertNotEqual(self.cli(source, "-o", alias).returncode, 0)
        self.assertEqual(hashlib.sha256(source.read_bytes()).digest(), original)
        self.assertEqual((out / "after.png").read_bytes(), original_after)

    def test_jpeg_orientation_icc_and_metadata_removed(self):
        source = self.root / "rotated.jpg"
        image = Image.new("RGB", (190, 100), (90, 130, 195))
        image.paste((225, 133, 63), (0, 0, 95, 100))
        exif = image.getexif()
        exif[274] = 6
        exif[270] = "private test metadata"
        srgb = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
        image.save(source, exif=exif, icc_profile=srgb, quality=95, subsampling=0)
        original = source.read_bytes()
        out = self.rendered(source, "-o", self.root / "jpg")
        with Image.open(source) as decoded, Image.open(out / "after.png") as after:
            self.assertEqual(after.size, (100, 190))
            self.assertFalse(after.getexif())
            self.assertEqual(after.info["srgb"], 0)
            correct = ImageOps.exif_transpose(decoded)
            self.assertEqual(after.getpixel((28, 16)), tuple(self.lut[v] for v in correct.getpixel((28, 16))))
            self.assertEqual(after.getpixel((30, 138)), tuple(self.lut[v] for v in correct.getpixel((30, 138))))
        self.assertEqual(source.read_bytes(), original)

    def test_unsupported_image_leaves_no_directory(self):
        rgba = self.root / "alpha.png"
        Image.new("RGBA", (3, 3)).save(rgba)
        invalid = self.root / "sample.nef"
        invalid.write_bytes(b"not an RGB export")
        target = self.root / "unused"
        for source in (rgba, invalid):
            run = self.cli(source, "-o", target)
            self.assertEqual(run.returncode, 1)
            self.assertFalse(target.exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
