#!/usr/bin/env python3
"""Compute frame-bracket timing for an already marked stock startup clip."""

import argparse
from decimal import Decimal
import json
from pathlib import Path
import re

EVENTS = ("glow", "image", "info", "warning")
PTS = re.compile(r"-?[0-9]{1,12}(?:\.[0-9]{1,9})?")


def timestamp_ms(document):
    frames = document.get("frames") if isinstance(document, dict) else None
    if not isinstance(frames, list) or not frames:
        raise ValueError("timestamps: expected a nonempty ffprobe frames array")
    times = []
    for index, frame in enumerate(frames):
        stamp = frame.get("best_effort_timestamp_time") if isinstance(frame, dict) else None
        if not isinstance(stamp, str) or not PTS.fullmatch(stamp):
            raise ValueError(f"frame {index}: missing or invalid best_effort_timestamp_time")
        time = Decimal(stamp).scaleb(3)
        if times and time < times[-1]:
            raise ValueError(f"frame {index}: timestamps are not in presentation order")
        times.append(time)
    return [time - times[0] for time in times]


def bracket(name, mark, times):
    if not isinstance(mark, dict) or set(mark) != {"before", "after"}:
        raise ValueError(f"{name}: expected before and after frame indexes")
    before, after = mark["before"], mark["after"]
    if (type(before) is not int or type(after) is not int
            or not 0 <= before < after < len(times)):
        raise ValueError(f"{name}: require 0 <= before < after < {len(times)}")
    if times[before] == times[after]:
        raise ValueError(f"{name}: frame timestamps tie; choose distinct timestamp bounds")
    return times[before], times[after]


def ms_text(value):
    fixed = format(value, "f")
    if value == 0:
        return "0"
    return fixed.rstrip("0").rstrip(".") if "." in fixed else fixed


def summarize(document, marks):
    times = timestamp_ms(document)
    if not isinstance(marks, dict):
        raise ValueError("marks: expected a JSON object")
    allowed = {"on", *EVENTS}
    unknown = marks.keys() - allowed
    if unknown:
        raise ValueError(f"marks: unknown fields: {', '.join(sorted(unknown))}")

    on = bracket("on", marks.get("on"), times)
    result = {"units": "ms", "clip_zero": "first_frame", "on": {
        "frames": marks["on"], "clip_ms": [ms_text(x) for x in on],
    }, "events": {}}
    for name in EVENTS:
        mark = marks.get(name)
        if mark is None:
            result["events"][name] = None
            continue
        lo, hi = bracket(name, mark, times)
        delta_lo, delta_hi = lo - on[1], hi - on[0]
        order = "after" if delta_lo > 0 else "before" if delta_hi < 0 else "unresolved"
        result["events"][name] = {
            "frames": mark, "clip_ms": [ms_text(lo), ms_text(hi)],
            "from_visible_on_ms": [ms_text(delta_lo), ms_text(delta_hi)],
            "order_vs_on": order,
        }
    return result


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def read_json(path):
    with path.open(encoding="utf-8") as source:
        return json.load(source, object_pairs_hook=unique_keys)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("timestamps", type=Path, help="ffprobe JSON for a single video stream")
    parser.add_argument("marks", type=Path, help="manual, zero-based before/after frame indexes")
    args = parser.parse_args()
    try:
        result = summarize(read_json(args.timestamps), read_json(args.marks))
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
