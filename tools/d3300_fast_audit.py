#!/usr/bin/env python3
"""Run cheap, deterministic D3300 static checks with SHA-keyed caching."""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


CHECKS = (
    "d3300_verify_camera_status.py", "d3300_info_disp_map.py",
    "d3300_tkernel_veneer_audit.py", "d3300_runtime_boundaries.py",
    "d3300_extension_seams.py", "d3300_info_consumer_candidates.py",
    "d3300_info_state_gates.py", "d3300_state_route_analyzer.py",
    "d3300_predicate_registry.py", "d3300_rom_predicate_matrix.py",
    "d3300_review_queue.py",
)


def fingerprint_for(root: Path) -> str:
    h = hashlib.sha256()
    for name in ("d3300_fast_audit.py", "d3300_recon.py", "d3300_lab.py", *CHECKS):
        h.update(name.encode() + b"\0" + (root / name).read_bytes())
    return h.hexdigest()


def read_success(path: Path, digest: str, fingerprint: str) -> dict | None:
    try:
        payload = json.loads(path.read_text())
    except (OSError, ValueError):
        return None
    if not isinstance(payload, dict) or payload.get("sha256") != digest:
        return None
    if payload.get("checks_fingerprint") != fingerprint:
        return None
    results = payload.get("checks")
    if not isinstance(results, list) or len(results) != len(CHECKS):
        return None
    for name, result in zip(CHECKS, results):
        if not isinstance(result, dict) or result.get("returncode") != 0:
            return None
        command = result.get("command")
        if not isinstance(command, list) or len(command) != 4 or command[-1] != "--verify":
            return None
        if not isinstance(command[1], str) or Path(command[1]).name != name:
            return None
    return payload


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("firmware", type=Path)
    ap.add_argument("--cache-dir", type=Path, default=Path(".audit-cache"))
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--verbose", action="store_true", help="Print full check results")
    args = ap.parse_args()
    fw = args.firmware.resolve()
    digest = sha256(fw)
    args.cache_dir.mkdir(parents=True, exist_ok=True)
    root = Path(__file__).resolve().parent
    fingerprint = fingerprint_for(root)
    cache = args.cache_dir / f"{digest}-{fingerprint}.json"
    cached = None if args.force else read_success(cache, digest, fingerprint)
    if cached is not None:
        print(f"CACHE {digest} {cache}")
        if args.verbose:
            print(json.dumps(cached, indent=2))
        return 0

    results = []
    for name in CHECKS:
        cmd = [sys.executable, str(root / name), str(fw), "--verify"]
        p = subprocess.run(cmd, text=True, capture_output=True)
        results.append({"command": cmd, "returncode": p.returncode, "stdout": p.stdout, "stderr": p.stderr})
        if p.returncode:
            print(p.stdout, end="")
            print(p.stderr, end="", file=sys.stderr)
            return p.returncode
    payload = {"firmware": str(fw), "sha256": digest, "checks_fingerprint": fingerprint, "checks": results}
    cache.write_text(json.dumps(payload, indent=2) + "\n")
    print(f"PASS {digest} {cache}")
    if args.verbose:
        print(json.dumps(payload, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
