#!/usr/bin/env python3
"""Replay a synthetic host display trace, not an LCD or firmware log."""

import argparse
from dataclasses import dataclass
import json
from pathlib import Path

NEXT_STATE = {
    "accepted": "queued",
    "rendered": "accepted",
    "latched": "rendered",
    "presented": "latched",
}
FIELDS = {"kind", "at_ms", "frame"}
KINDS = {"queued", *NEXT_STATE, "dropped"}


@dataclass
class Work:
    caption: str | None
    state: str = "queued"


def replay(trace):
    if (not isinstance(trace, dict) or set(trace) != {"source", "events"}
            or trace["source"] != "synthetic" or not isinstance(trace["events"], list)):
        raise ValueError("expected a synthetic trace with an events array")

    work = {}
    first_accepted = first_presented = current_presented = None
    last_time = last_frame = -1
    for index, event in enumerate(trace["events"]):
        def fail(reason):
            raise ValueError(f"event {index}: {reason}")

        if not isinstance(event, dict) or not isinstance(event.get("kind"), str):
            fail("expected an event with a kind")
        kind = event["kind"]
        if kind not in KINDS:
            fail(f"unknown kind {kind!r}")
        expected = FIELDS | ({"caption"} if kind in {"queued", "presented"} else set())
        if set(event) != expected:
            fail(f"{kind}: invalid event fields")
        at, frame = event["at_ms"], event["frame"]
        if type(at) is not int or at < 0 or at < last_time:
            fail("at_ms must be nonnegative and nondecreasing")
        last_time = at
        if type(frame) is not int or frame < 0:
            fail("frame must be a nonnegative integer")
        caption = event.get("caption")
        if caption is not None and not isinstance(caption, str):
            fail("caption must be an exact string or null")

        if kind == "queued":
            if frame <= last_frame:
                fail("queued frame IDs must increase; IDs cannot be recycled")
            work[frame] = Work(caption)
            last_frame = frame
            continue
        if frame not in work:
            fail("frame was not queued")
        current = work[frame]
        if kind == "dropped":
            if current.state in {"dropped", "presented"}:
                fail("frame is already terminal")
            current.state = kind
            continue
        if current.state != NEXT_STATE[kind]:
            fail(f"{kind} requires the same frame in state {NEXT_STATE[kind]}")
        if kind == "accepted" and first_accepted is None:
            first_accepted = {"frame": frame, "at_ms": at}
        if kind == "presented":
            if current_presented is not None and frame <= current_presented["frame"]:
                fail("stale frame cannot replace a newer visible frame")
            if caption != current.caption:
                fail("observed presentation caption differs from queued caption")
            current_presented = {"frame": frame, "at_ms": at, "caption": caption}
            if first_presented is None:
                first_presented = current_presented
        current.state = kind

    return {
        "source": "synthetic",
        "physical_lcd_verified": False,
        "first_accepted": first_accepted,
        "first_model_presented": first_presented,
        "current_model_presented": current_presented,
        "frame_states": {str(frame): item.state for frame, item in work.items()},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace", type=Path)
    parser.add_argument("--expect-first-caption", help="fail if exact first presentation is absent")
    args = parser.parse_args()
    try:
        with args.trace.open(encoding="utf-8") as source:
            result = replay(json.load(source))
        first = result["first_model_presented"]
        if args.expect_first_caption is not None:
            if first is None:
                raise ValueError("no synthetic presentation was observed")
            if first["caption"] != args.expect_first_caption:
                raise ValueError("first observed presentation did not have the expected caption")
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
