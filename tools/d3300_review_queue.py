#!/usr/bin/env python3
"""Rank predicate-registry functions for compact, evidence-first review."""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import struct
from pathlib import Path

import d3300_predicate_registry as registry
import d3300_rom_predicate_matrix as matrix


def normalize_halfword(value: int) -> int:
    """Remove common Thumb immediates while retaining rough instruction shape."""
    if value & 0xF000 == 0xD000:  # conditional branch / SVC class
        return value & 0xFF00
    if value & 0xF800 == 0xE000:  # unconditional branch
        return 0xE000
    if value & 0xF800 == 0x4800:  # literal load
        return value & 0xFF00
    if value & 0xF800 in (0x2000, 0x2800, 0x3000, 0x3800):
        return value & 0xFF00  # MOV/CMP/ADD/SUB immediate
    if value & 0xF800 in (0xF000, 0xF800):
        return value & 0xF800  # wide branch halves and related encodings
    return value


def analyze(data: bytes, limit: int = 20) -> dict:
    predicates = registry.analyze(data)
    selection = matrix.analyze(data)
    candidate_by_index = {
        item["index"]: item["candidate_ids"] for item in predicates["records"]
    }
    candidate_frequency = {
        item["property_id"]: item["functions"] for item in predicates["top_counts"]
    }
    active_rows: collections.Counter[int] = collections.Counter()
    for row in selection["nonzero"]:
        active_rows.update(row["enabled_indices"])

    spans=registry.function_spans(data)
    registry_index={function:index for index,(function,_end) in enumerate(spans)}
    raw = []
    for index, (function, end) in enumerate(spans):
        normalized = bytearray()
        direct_calls=[]
        for address in range(function, end, 2):
            value = struct.unpack_from("<H", data, address - registry.BASE)[0]
            normalized += struct.pack("<H", normalize_halfword(value))
            if address+3<end and value&0xF800==0xF000:
                second=struct.unpack_from("<H",data,address+2-registry.BASE)[0]
                if second&0xD000==0xD000:
                    direct_calls.append(registry.thumb_branch_target(data,address))
        direct_calls=sorted(set(direct_calls))
        raw.append({
            "index": index,
            "function": f"0x{function | 1:08X}",
            "end": f"0x{end:08X}",
            "bytes": end - function,
            "shape": hashlib.sha256(normalized).hexdigest()[:16],
            "candidate_ids": candidate_by_index.get(index, []),
            "rom_rows": active_rows[index],
            "direct_calls": [f"0x{target:08X}" for target in direct_calls],
            "registry_callees": [registry_index[target] for target in direct_calls
                                  if target in registry_index],
        })

    shape_sizes = collections.Counter(item["shape"] for item in raw)
    for item in raw:
        ids = item["candidate_ids"]
        rare = sum(1 for value in ids if candidate_frequency[value] <= 2)
        opaque = not ids
        item["shape_cluster_size"] = shape_sizes[item["shape"]]
        item["score"] = (
            (10 if opaque else 0)
            + (6 if item["rom_rows"] else 0)
            + min(5, rare)
            + (2 if item["shape_cluster_size"] == 1 else 0)
        )
        item["reason"] = {
            "no_query_candidate": opaque,
            "selected_by_static_rom": bool(item["rom_rows"]),
            "rare_candidate_ids": rare,
            "unique_shape": item["shape_cluster_size"] == 1,
        }
    queue = sorted(raw, key=lambda item: (-item["score"], -item["rom_rows"], item["index"]))
    return {
        "sha256": predicates["sha256"],
        "registry_entries": len(raw),
        "unique_shapes": len(shape_sizes),
        "opaque_entries": sum(not item["candidate_ids"] for item in raw),
        "output_limit": min(limit, len(queue)),
        "queue": queue[:limit],
        "warning": "triage ranking only; normalized shapes and query candidates do not prove semantics",
    }


def verify(result: dict) -> bool:
    return (
        result["sha256"] == registry.SHA256
        and result["registry_entries"] == 123
        and result["unique_shapes"] == 98
        and result["opaque_entries"] == 19
        and bool(result["queue"])
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("firmware", type=Path)
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if args.limit < 1:
        parser.error("--limit must be positive")
    result = analyze(args.firmware.read_bytes(), args.limit)
    if args.verify and not verify(result):
        raise SystemExit("review queue changed")
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
