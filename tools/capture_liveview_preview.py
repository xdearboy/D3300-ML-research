#!/usr/bin/env python3
"""Manually capture one USB preview and render it locally."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile


PREVIEW = Path(__file__).resolve().parents[1] / "build" / "d3300_liveview_preview"
CAPTURE = ("gphoto2", "--quiet", "--capture-preview", "--stdout")
DECODE = (
    "ffmpeg", "-nostdin", "-v", "error", "-i", "pipe:0",
    "-frames:v", "1", "-pix_fmt", "gray", "-c:v", "pgm", "-f", "image2pipe", "pipe:1",
)


def run_stage(name, argv, source, target):
    try:
        subprocess.run(argv, stdin=source, stdout=target, check=True, timeout=20)
    except FileNotFoundError as exc:
        raise RuntimeError(f"{name}: executable not found: {argv[0]}") from exc
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"{name}: timed out") from exc
    except subprocess.CalledProcessError as exc:
        raise RuntimeError(f"{name}: exited with status {exc.returncode}") from exc
    if target.tell() == 0:
        raise RuntimeError(f"{name}: no frame produced")
    target.seek(0)


def capture(output):
    if not PREVIEW.is_file() or not os.access(PREVIEW, os.X_OK):
        raise RuntimeError("Run make build/d3300_liveview_preview before connecting a camera")
    if output.is_dir():
        raise RuntimeError("Output must be a file, not a directory")
    temp = None
    try:
        # Stage in the output directory so os.replace remains atomic.
        with tempfile.NamedTemporaryFile(dir=output.parent, prefix=".d3300-preview-", delete=False) as preview:
            temp = Path(preview.name)
            with tempfile.TemporaryFile() as raw, tempfile.TemporaryFile() as pgm:
                run_stage("Capture", CAPTURE, subprocess.DEVNULL, raw)
                run_stage("Decode", DECODE, raw, pgm)
                run_stage("Render", (PREVIEW,), pgm, preview)
        os.replace(temp, output)
        temp = None
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", action="store_true", required=True, help="opt in to one preview capture now")
    parser.add_argument("output", type=Path, help="PPM path; replaced only after successful rendering")
    args = parser.parse_args()
    try:
        capture(args.output)
    except (OSError, RuntimeError) as exc:
        print(exc, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
