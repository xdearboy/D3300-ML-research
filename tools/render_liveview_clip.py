#!/usr/bin/env python3
"""Render a bounded, silent D3300 photo-assist preview from a local video."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile


PREVIEW = Path(__file__).resolve().parents[1] / "build" / "d3300_liveview_preview"
FPS = 12
SECONDS = 15
WIDTH, HEIGHT = 640, 360
MAX_FRAMES = FPS * SECONDS
FFMPEG = ("ffmpeg", "-nostdin", "-v", "error", "-protocol_whitelist", "file")
FILTERS = (
    f"fps={FPS},scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=decrease,"
    f"pad={WIDTH}:{HEIGHT}:(ow-iw)/2:(oh-ih)/2,setsar=1,format=gray"
)


def run_stage(label, argv, *, timeout=20, **streams):
    try:
        subprocess.run(argv, check=True, timeout=timeout, **streams)
    except FileNotFoundError as exc:
        raise RuntimeError(f"{label}: executable not found: {argv[0]}") from exc
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"{label}: timed out") from exc
    except subprocess.CalledProcessError as exc:
        raise RuntimeError(f"{label}: exited with status {exc.returncode}") from exc


def render_clip(source, output):
    if not PREVIEW.is_file() or not os.access(PREVIEW, os.X_OK):
        raise RuntimeError("Run make build/d3300_liveview_preview first")
    if not source.is_file():
        raise RuntimeError("Input must be an existing local video file")
    if output.suffix.lower() != ".mp4" or output.is_dir() or source.resolve() == output.resolve():
        raise RuntimeError("Output must be a different MP4 file")
    if output.exists() and source.samefile(output):
        raise RuntimeError("Output refers to the input")

    staged = None
    try:
        with tempfile.TemporaryDirectory(prefix="d3300-clip-") as directory:
            tmp = Path(directory)
            run_stage(
                "Decode",
                (*FFMPEG, "-i", source.resolve(), "-map", "0:v:0", "-an", "-sn", "-dn",
                 "-vf", FILTERS, "-t", str(SECONDS), "-frames:v", str(MAX_FRAMES),
                 "-threads", "1", "-c:v", "pgm", tmp / "frame-%04d.pgm"),
            )
            frames = sorted(tmp.glob("frame-*.pgm"))
            if not frames or len(frames) > MAX_FRAMES:
                raise RuntimeError("Decode: invalid frame count")

            header = f"P6\n{WIDTH} {HEIGHT}\n255\n".encode()
            for index, frame in enumerate(frames, start=1):
                if frame.name != f"frame-{index:04d}.pgm":
                    raise RuntimeError("Decode: discontinuous frame sequence")
                composite = tmp / f"overlay-{index:04d}.ppm"
                with frame.open("rb") as luma, composite.open("w+b") as result:
                    run_stage(f"Render frame {index}", (PREVIEW,), timeout=3, stdin=luma, stdout=result)
                    result.seek(0)
                    if result.read(len(header)) != header or result.seek(0, os.SEEK_END) != len(header) + WIDTH * HEIGHT * 3:
                        raise RuntimeError(f"Render frame {index}: unexpected output dimensions")
                frame.unlink()

            with tempfile.NamedTemporaryFile(dir=output.parent, suffix=".mp4", prefix=".d3300-clip-", delete=False) as handle:
                staged = Path(handle.name)
            run_stage(
                "Encode",
                (*FFMPEG, "-y", "-framerate", str(FPS), "-i", tmp / "overlay-%04d.ppm",
                 "-an", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-movflags", "+faststart", staged),
            )
            if staged.stat().st_size == 0:
                raise RuntimeError("Encode: empty MP4")
            os.replace(staged, output)
            staged = None
    finally:
        if staged is not None:
            staged.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="local video file")
    parser.add_argument("output", type=Path, help="output MP4; replaced only on success")
    args = parser.parse_args()
    try:
        render_clip(args.input, args.output)
    except (OSError, RuntimeError) as exc:
        print(exc, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
