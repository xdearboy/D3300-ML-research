#!/usr/bin/env python3
"""Check static consumers of the D3300 graphics status word; no device access."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from d3300_info_table_evidence import SIZE, assert_equal, h, u32
from d3300_thumb_caption_probe import exact_image

LO, HI = 0x91610000, 0x91660000
ACCESSOR, WAIT = 0x9164F718, 0x9164F768
REGISTRATION, PBUFFER_DRAIN = 0x9164381C, 0x9163F590


def branch_target(address, word):
    offset = word & 0xFFFFFF
    if offset & 0x800000:
        offset -= 1 << 24
    return address + 8 + 4 * offset


def immediate(word):
    rotate = 2 * ((word >> 8) & 15)
    imm = word & 255
    return ((imm >> rotate) | (imm << (32 - rotate))) & 0xFFFFFFFF


def check_call(data, at, target):
    word = u32(data, at)
    assert_equal(word >> 24, 0xEB, "unconditional ARM BL")
    assert_equal(branch_target(at, word), target, "direct stock call destination")


def matching_tests(data):
    for at in range(LO, HI - 12, 4):
        move, call, test = (u32(data, at + n) for n in (0, 4, 8))
        if (move >> 12 == 0xE3A00 and immediate(move) == 0x20
                and call >> 24 == 0xEB and branch_target(at + 4, call) == ACCESSOR
                and test >> 12 == 0xE3100 and immediate(test) == 0x2A4):
            yield at


def verify(data):
    exact_image(data)
    matches = tuple(matching_tests(data))
    direct, with_conditional, other = [], [], []
    for at in matches:
        tails = [n for n in (12, 16, 20, 24)
                 if u32(data, at + n) >> 24 == 0x1A and branch_target(at + n, u32(data, at + n)) == at]
        if tails == [12]:
            direct.append(at)
        elif len(tails) == 1:
            with_conditional.append(at)
        else:
            other.append(at)
    for at in (0x91643838, PBUFFER_DRAIN, 0x9161B760):
        assert_equal(at in direct, True, "known nonzero back-edge returns to same status read")

    # From the independent routine's prologue to the poll, all seven
    # instructions are unconditional and none is a call or branch.
    for at in range(REGISTRATION, 0x91643838, 4):
        word = u32(data, at)
        assert_equal(word >> 28, 14, "unconditional entry to independent poll")
        assert_equal((word >> 25) & 7 != 5, True, "no branch or call precedes independent poll")
    first = u32(data, REGISTRATION)
    assert_equal(first >> 16, 0xE92D, "entry saves the stack frame")
    for at, target in ((0x91643850, 0x916584E8), (0x91643860, 0x916583CC),
                       (0x91643880, 0x9163F5F8), (0x9163F5BC, 0x9164FB54),
                       (0x9161B75C, 0x91618F90), (0x91618FE0, WAIT), (0x9163F528, WAIT)):
        check_call(data, at, target)

    fields = []
    for call_site, at, lsb in ((0x9161E760, 0x9161E764, 24), (0x9161EE70, 0x9161EE78, 26)):
        move = u32(data, call_site - 4)
        assert_equal(move >> 12 == 0xE3A00 and immediate(move) == 0x20, True, "same status offset")
        check_call(data, call_site, ACCESSOR)
        field = u32(data, at)
        assert_equal(field & 0xFFE00070, 0xE7E00050, "ARM UBFX")
        assert_equal(((field >> 7) & 31, ((field >> 16) & 31)+1, (field >> 12) & 15, field & 15),
                     (lsb, 2, 0, 0), "different users extract two upper status bits")
        fields.append({"rom": h(at), "lsb": lsb, "width": 2})
    return {"rom_scan": [h(LO), h(HI)], "mask": h(0x2A4),
            "candidate_sequences": len(matches), "direct_nonzero_loops": len(direct),
            "nonzero_loops_with_intervening_instructions": len(with_conditional),
            "other_continuations": len(other), "pre_setup_loop": h(0x91643838),
            "post_submit_loop": h(PBUFFER_DRAIN), "alternate_submit_loop": h(0x9161B760),
            "other_fields_on_same_word": fields,
            "hardware_observations": 0}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("firmware", type=Path)
    args = parser.parse_args()
    with args.firmware.open("rb") as stream:
        print(json.dumps(verify(stream.read(SIZE + 1)), indent=2))
