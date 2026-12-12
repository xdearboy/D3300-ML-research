#!/usr/bin/env python3
"""Offline 8-bit RGB preview of the project's Classic Chrome tone LUT."""

import argparse
import io
from pathlib import Path
import subprocess
import sys
import warnings

try:
    from PIL import Image, ImageCms, ImageDraw, ImageFont, ImageOps, PngImagePlugin
except ImportError:
    raise SystemExit("Install Pillow >= 10.1: python3 -m pip install 'Pillow>=10.1'") from None


LUT_TOOL = Path(__file__).resolve().parents[1] / "build" / "d3300_film_curve_demo"


def read_lut() -> list[int]:
    if not LUT_TOOL.is_file():
        raise ValueError("Build the LUT first: make demo-film-curve")
    values = [
        int(value)
        for value in subprocess.check_output([LUT_TOOL, "--lut-u8"], text=True).split()
    ]
    if (
        len(values) != 256
        or not all(0 <= value <= 255 for value in values)
        or values != sorted(values)
    ):
        raise ValueError("Expected 256 monotone 8-bit curve samples")
    return values


def load_srgb(source: Path) -> Image.Image:
    with warnings.catch_warnings():
        warnings.simplefilter("error", Image.DecompressionBombWarning)
        with Image.open(source, formats=("JPEG", "PNG")) as image:
            if image.mode != "RGB" or "transparency" in image.info:
                raise ValueError("Export an opaque RGB JPEG or PNG in sRGB")
            if getattr(image, "n_frames", 1) != 1:
                raise ValueError("Use a still image, not an animated PNG")
            profile = image.info.get("icc_profile")
            if not profile and image.getexif().get_ifd(0x8769).get(0xa001) not in (None, 1):
                raise ValueError("Non-sRGB EXIF without an ICC profile; export as sRGB")
            corrected = ImageOps.exif_transpose(image)
    if profile:
        corrected = ImageCms.profileToProfile(
            corrected, io.BytesIO(profile), ImageCms.createProfile("sRGB"),
            renderingIntent=ImageCms.Intent.RELATIVE_COLORIMETRIC,
            outputMode="RGB",
        )
    corrected.info.clear()
    return corrected


def synthetic_rgb() -> Image.Image:
    image = Image.new("RGB", (768, 384), "#131920")
    draw = ImageDraw.Draw(image)
    for x in range(image.width):
        v = x // 3
        draw.line((x, 0, x, 107), fill=(v, v, v))
    swatches = [
        (185, 71, 66), (212, 150, 103), (216, 173, 81), (101, 132, 79),
        (74, 145, 145), (85, 106, 176), (151, 92, 163), (201, 140, 165),
    ]
    for i, rgb in enumerate(swatches):
        start = i * 96
        for y in range(108, 384):
            level = (y - 108) / 275
            if level < 0.5:
                color = tuple(round(v * (0.25 + 1.5 * level)) for v in rgb)
            else:
                color = tuple(round(v + (255 - v) * (level - 0.5) * 1.5) for v in rgb)
            draw.line((start, y, start + 95, y), fill=color)
    return image


def comparison(before: Image.Image, after: Image.Image) -> Image.Image:
    before = before.copy()
    after = after.copy()
    before.thumbnail((760, 760), Image.Resampling.LANCZOS)
    after.thumbnail((760, 760), Image.Resampling.LANCZOS)
    w, h = before.size
    column = max(w, 172)
    surface = Image.new("RGB", (column * 2 + 60, h + 62), "#141a22")
    for x, image, label in ((20, before, "BEFORE / sRGB"), (40 + column, after, "AFTER / project LUT")):
        ImageDraw.Draw(surface).text(
            (x, 15), label, font=ImageFont.load_default(size=17), fill="#eaf0f6",
        )
        surface.paste(image, (x, 43))
    return surface


def write_outputs(destination: Path, images: dict[str, Image.Image]) -> None:
    destination.mkdir(mode=0o700)
    created = []
    try:
        # Mark the output's color space without copying input metadata or an ICC timestamp.
        png_info = PngImagePlugin.PngInfo()
        png_info.add(b"sRGB", b"\x00")
        for filename, image in images.items():
            path = destination / filename
            with path.open("xb") as file:
                created.append(path)
                image.save(file, format="PNG", pnginfo=png_info)
    except BaseException:
        for path in created:
            path.unlink()
        destination.rmdir()
        raise


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", nargs="?", type=Path, help="opaque RGB JPEG/PNG export (not NEF)")
    parser.add_argument("--demo", action="store_true", help="use built-in synthetic RGB swatches")
    parser.add_argument("-o", "--output-dir", required=True, type=Path, help="new directory; never overwritten")
    args = parser.parse_args()
    if args.demo == (args.source is not None):
        parser.error("Pass either an image or --demo, not both")
    try:
        if args.output_dir.exists() or args.output_dir.is_symlink():
            raise ValueError(f"Output already exists: {args.output_dir}")
        lut = read_lut()
        before = synthetic_rgb() if args.demo else load_srgb(args.source)
        after = before.point(lut * 3)
        images = {"after.png": after, "before-after.png": comparison(before, after)}
        if args.demo:
            images["before.png"] = before
        write_outputs(args.output_dir, images)
    except (
        Image.DecompressionBombError, Image.DecompressionBombWarning, ImageCms.PyCMSError,
        OSError, ValueError, subprocess.SubprocessError,
    ) as exc:
        print(f"Film preview: {exc}", file=sys.stderr)
        return 1
    print(args.output_dir / "before-after.png")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
