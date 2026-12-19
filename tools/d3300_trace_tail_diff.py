#!/usr/bin/env python3
"""Compare already exported CPU-side D3300 command traces. No hardware I/O."""

import argparse
import json
from pathlib import Path
import re

WORD = re.compile(r"0x[0-9A-Fa-f]{8}")


def need(condition, reason):
    if not condition:
        raise ValueError(reason)


def words(values):
    need(isinstance(values, list) and all(isinstance(s, str) and WORD.fullmatch(s)
                                         for s in values), "expected an array of 32-bit words")
    return [int(value, 16) for value in values]


def hex_word(word):
    return f"0x{word:08X}"


def read_report(directory, filename):
    with (directory / filename).open(encoding="utf-8") as file:
        return json.load(file)


def compare(directory):
    image = read_report(directory, "verified-info-lens-draw.json")["stock_image"]
    pbuffer = read_report(directory, "verified-pbuffer-blocker.json")["native_pbuffer"]
    flips = read_report(directory, "verified-info-gpu-flip.json")
    pool = read_report(directory, "verified-info-gpu-command-pool.json")
    clear = words(image["queued_words"])
    suffix = words(pbuffer["native_appended_words"])
    clear_submit = image["independent_captured_submission"]["captured_registers_ready_fixture"]
    need(len(clear) == 59 and clear_submit["0x54"] == 58,
         "unexpected isolated clear words or submit count")
    need(len(suffix) == 8 and pbuffer["combined_pending_words"] == 67,
         "unexpected pbuffer length or suffix")
    need(pbuffer["pbuffer_returned"] is False, "pbuffer trace boundary has changed")
    need(len(flips["flips"]) == 2, "expected two flip directions")

    by_comparison = {}
    fixtures = [
        ("flip_0_to_1", flips["flips"][0], 24, [2]),
        ("flip_1_to_0", flips["flips"][1], 24, [2, 3]),
        ("flip_clean_targets", flips["negative_clean_targets"], 8, [2]),
        ("flip_real_command_slot", pool["real_slot_submission"], 24, [2]),
    ]
    for name, trace, expected_length, expected_diff in fixtures:
        batch = words(trace["commands"])
        registers = trace["synthetic_registers"]
        need(len(batch) == expected_length and registers["0x54"] == expected_length - 1,
             f"{name}: command length and count-minus-one disagree with this capture")
        offset = len(batch) - len(suffix)
        tail = batch[offset:]
        diff = [i for i, word in enumerate(tail) if word != suffix[i]]
        need(diff == expected_diff, f"{name}: recorded suffix difference changed")
        occurrence = [i for i in range(0, len(batch) - 1, 2)
                      if batch[i:i + 2] == suffix[2:4]]
        need(occurrence == ([] if expected_length == 8 else [0]),
             f"{name}: position of the pbuffer second pair changed")
        by_comparison[name] = {
            "batch_words": len(batch),
            "tail_start_index": offset,
            "submit_base": registers["0x50"],
            "submit_count_minus_one": registers["0x54"],
            "pbuffer_second_pair_elsewhere_in_batch": occurrence,
            "tail_differences": [
                {"tail_index": i, "pbuffer": hex_word(suffix[i]), "flip": hex_word(tail[i])}
                for i in diff
            ],
        }
    need(clear_submit["0x50"] == by_comparison["flip_real_command_slot"]["submit_base"],
         "clear and real-command-slot trace no longer share the recorded submit base")
    return {
        "evidence": "published warm CPU-side captures only",
        "independent_device_completion_verified": False,
        "clear_submit": {"words": len(clear), "base": clear_submit["0x50"], "count_minus_one": 58},
        "pbuffer": {"pending_words": pbuffer["combined_pending_words"], "suffix_words": len(suffix),
                    "normalized_dump_contains_full_batch": False},
        "comparisons": by_comparison,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reports", type=Path, help="directory with the four exported PR #1 JSON reports")
    args = parser.parse_args()
    try:
        result = compare(args.reports)
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error(str(error))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
