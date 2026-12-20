"""Exercise the local capture entry point without attaching a camera."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


WRAPPER = Path(__file__).resolve().parents[1] / "tools" / "capture_liveview_preview.py"

FAKE = r"""
import os
from pathlib import Path
import sys

name = Path(sys.argv[0]).name
case = os.environ["D3300_TEST_CASE"]
with open(os.environ["D3300_TEST_TRACE"], "a") as log:
    print(name, file=log)
if name == "gphoto2":
    assert sys.argv[1:] == ["--quiet", "--capture-preview", "--stdout"]
    if case == "capture":
        sys.stdout.buffer.write(b"partial")
        sys.exit(7)
    if case != "empty":
        sys.stdout.buffer.write(b"synthetic-image")
else:
    assert sys.argv[1:] == [
        "-nostdin", "-v", "error", "-i", "pipe:0", "-frames:v", "1",
        "-pix_fmt", "gray", "-c:v", "pgm", "-f", "image2pipe", "pipe:1",
    ]
    assert sys.stdin.buffer.read() == b"synthetic-image"
    if case == "decode":
        sys.stdout.buffer.write(b"P5")
        sys.exit(8)
    body = b"" if case == "render" else bytes([14, 68])
    sys.stdout.buffer.write(b"P5\n2 1\n255\n" + body)
"""


class CapturePreviewTest(unittest.TestCase):
    def invoke(self, case, opt_in=True):
        with tempfile.TemporaryDirectory() as directory:
            tmp = Path(directory)
            trace = tmp / "trace"
            dest = tmp / "output.ppm"
            dest.write_bytes(b"existing")
            for name in ("gphoto2", "ffmpeg"):
                fake = tmp / name
                fake.write_text(f"#!{sys.executable}\n" + FAKE)
                fake.chmod(0o700)
            env = dict(os.environ, PATH=str(tmp) + os.pathsep + os.environ.get("PATH", ""),
                       D3300_TEST_CASE=case, D3300_TEST_TRACE=str(trace))
            args = ["--capture"] if opt_in else []
            proc = subprocess.run([sys.executable, WRAPPER, *args, dest], capture_output=True, env=env, timeout=5)
            self.assertEqual(list(tmp.glob(".d3300-preview-*")), [])
            return proc, dest.read_bytes(), trace.read_text().splitlines() if trace.exists() else []

    def test_requires_explicit_capture(self):
        proc, output, trace = self.invoke("success", opt_in=False)
        self.assertEqual((proc.returncode, output, trace), (2, b"existing", []))

    def test_success_replaces_output(self):
        proc, output, trace = self.invoke("success")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(output, b"P6\n2 1\n255\n" + bytes([14]) * 3 + bytes([68]) * 3)
        self.assertEqual(trace, ["gphoto2", "ffmpeg"])

    def test_failures_preserve_existing_output(self):
        for case, message, expected_trace in (
            ("capture", b"Capture", ["gphoto2"]),
            ("empty", b"no frame produced", ["gphoto2"]),
            ("decode", b"Decode", ["gphoto2", "ffmpeg"]),
            ("render", b"Render", ["gphoto2", "ffmpeg"]),
        ):
            with self.subTest(case=case):
                proc, output, trace = self.invoke(case)
                self.assertEqual(proc.returncode, 1)
                self.assertIn(message, proc.stderr)
                self.assertEqual(output, b"existing")
                self.assertEqual(trace, expected_trace)


if __name__ == "__main__":
    unittest.main()
