"""CLI integration for bounded clip rendering without camera access."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


RENDER = Path(__file__).resolve().parents[1] / "tools" / "render_liveview_clip.py"

FAKE = r"""
import os
from pathlib import Path
import sys

case = os.environ["D3300_CLIP_TEST_CASE"]
output = Path(sys.argv[-1])
if output.suffix == ".pgm":
    if case == "decode":
        sys.exit(7)
    if case == "truncated":
        output.with_name("frame-0001.pgm").write_bytes(b"P5\n640 360\n255\n\x00")
    elif case == "gap":
        output.with_name("frame-0002.pgm").touch()
    else:
        output.with_name("frame-0001.pgm").write_bytes(b"P5\n640 360\n255\n" + bytes([30]) * (640 * 360))
else:
    output.write_bytes(b"partial")
    sys.exit(8)
"""


class LiveViewClipTest(unittest.TestCase):
    def test_errors_leave_existing_output(self):
        for case, message in (
            ("decode", b"Decode: exited"),
            ("truncated", b"Render frame 1"),
            ("gap", b"discontinuous"),
            ("encode", b"Encode: exited"),
        ):
            with self.subTest(case=case), tempfile.TemporaryDirectory() as directory:
                tmp = Path(directory)
                source, output = tmp / "source.mp4", tmp / "output.mp4"
                source.touch()
                output.write_bytes(b"existing")
                fake = tmp / "ffmpeg"
                fake.write_text(f"#!{sys.executable}\n" + FAKE)
                fake.chmod(0o700)
                env = dict(os.environ, PATH=str(tmp) + os.pathsep + os.environ.get("PATH", ""),
                           D3300_CLIP_TEST_CASE=case)
                run = subprocess.run([sys.executable, RENDER, source, output], capture_output=True, env=env, timeout=10)
                self.assertEqual(run.returncode, 1)
                self.assertIn(message, run.stderr)
                self.assertEqual(output.read_bytes(), b"existing")
                self.assertEqual(list(tmp.glob(".d3300-clip-*")), [])

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg tools unavailable")
    def test_moving_output_is_playable(self):
        with tempfile.TemporaryDirectory() as directory:
            source, output = Path(directory) / "in.mp4", Path(directory) / "out.mp4"
            subprocess.run(
                ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=320x240:rate=12",
                 "-frames:v", "7", "-threads", "1", "-c:v", "mpeg4", source],
                check=True, timeout=10,
            )
            run = subprocess.run([sys.executable, RENDER, source, output], capture_output=True, timeout=20)
            self.assertEqual(run.returncode, 0, run.stderr)
            metadata = subprocess.check_output(
                ["ffprobe", "-v", "error", "-show_streams", "-of", "json", output], timeout=10,
            )
            (video,) = json.loads(metadata)["streams"]
            self.assertEqual((video["codec_name"], video["width"], video["height"]), ("h264", 640, 360))
            self.assertEqual((video["r_frame_rate"], video["nb_frames"]), ("12/1", "7"))
            hashes = subprocess.check_output(
                ["ffmpeg", "-v", "error", "-i", output, "-f", "framemd5", "-"], timeout=10,
            )
            frames = [line.rsplit(b",", 1)[-1] for line in hashes.splitlines() if not line.startswith(b"#")]
            self.assertEqual(len(frames), 7)
            self.assertGreater(len(set(frames)), 1)


if __name__ == "__main__":
    unittest.main()
