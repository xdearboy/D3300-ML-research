import contextlib
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import d3300_fast_audit as audit


class FastAuditTest(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root = Path(td.name)
        self.fw = self.root / "fw.bin"
        self.fw.write_bytes(b"synthetic firmware")
        self.cache_dir = self.root / "cache"

    def run_checks(self, *args):
        argv = ["audit", str(self.fw), "--cache-dir", str(self.cache_dir), *args]
        output = io.StringIO()
        result = subprocess.CompletedProcess([], 0, stdout="sample details", stderr="")
        with patch.object(sys, "argv", argv), patch.object(audit.subprocess, "run", return_value=result) as run:
            with contextlib.redirect_stdout(output):
                self.assertEqual(audit.main(), 0)
        return run.call_count, output.getvalue()

    def test_quiet_cache_hit_verbose_and_force(self):
        calls, output = self.run_checks()
        self.assertEqual(calls, len(audit.CHECKS))
        self.assertIn("PASS", output)
        calls, output = self.run_checks()
        self.assertEqual(calls, 0)
        self.assertIn("CACHE " + hashlib.sha256(self.fw.read_bytes()).hexdigest(), output)
        self.assertEqual(len(output.splitlines()), 1)
        self.assertIn("sample details", self.run_checks("--verbose")[1])
        self.assertEqual(self.run_checks("--force")[0], len(audit.CHECKS))

    def test_invalid_cache_reruns_checks(self):
        self.run_checks()
        cache, = self.cache_dir.glob("*.json")
        payload = json.loads(cache.read_text())
        payload["checks"][0]["returncode"] = 1
        for bad in ("{", "{}", json.dumps(payload)):
            with self.subTest(bad=bad[:8]):
                cache.write_text(bad)
                self.assertEqual(self.run_checks()[0], len(audit.CHECKS))

    def test_dependency_changes_invalidate_cache(self):
        for name in ("d3300_fast_audit.py", "d3300_recon.py", "d3300_lab.py", *audit.CHECKS):
            (self.root / name).write_bytes(b"original")
        for dependency in ("d3300_recon.py", "d3300_lab.py", audit.CHECKS[-1]):
            before = audit.fingerprint_for(self.root)
            (self.root / dependency).write_bytes(b"changed")
            self.assertNotEqual(before, audit.fingerprint_for(self.root))


if __name__ == "__main__":
    unittest.main()
