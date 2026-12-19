#!/usr/bin/env python3
"""Compare the C1.02 B warm INFO caption probes without a completion stub.

Run from the repository root with its pinned Unicorn build:
  python tools/d3300_unicorn_info_caption_compare.py /path/to/b860_102.bin

Reference Linux x86_64 result, using Unicorn 68d7ca62929e03d0b96903c890060d382d00ef0d:
both captions queue the same 59 clear words and fault on the first unmapped
status read, with the sentinel unchanged. A *separate* native glyph call
selects a different first glyph, stopping before OpenVG handles it. This is
not an end-to-end caption submit, completed GPU command, or LCD/boot trace.
"""

import hashlib
import json
import struct
import sys
from pathlib import Path

import d3300_unicorn_info_lens_draw as lens


class BeforeDevice(lens.Run):
    def device_boundary(self, slots, ring, words):
        # Trace the real submit entry without creating a graphics register.
        for lo,hi in ((0x916185D8,0x916185EC),(0x91613764,0x91613774),(0x9164F74C,0x9164F764)):
            self.code(lo,hi)
        for word in (0x91617688,0x9164F764):
            self.literal(word)
        try:
            self.native(lens.rt(0x916185D8),thumb=False)
        except lens.ProbeFault as exc:
            expected=f"unmapped/protected memory at 0xA1100020 (4 bytes), PC={lens.h(lens.rt(0x9164F754))}"
            lens.assert_equal(str(exc),expected,"same first unmodelled hardware read")
            return {"status": "blocked_before_mmio_submission", "unmodeled_status":"0xA1100020"}
        raise lens.ProbeFault("unexpected return from guarded stock submission")
def main():
    data=Path(sys.argv[1]).read_bytes()
    profiles=[]
    font,evidence=lens.native_layout(data,profiles=profiles)
    stock=evidence["captions"][-1]
    lens.assert_equal(stock["text"],"Объектив не присоединен","stock RU warning input")
    widget,metadata,_=profiles[-1]
    parameters,style=lens.stock_parameters(data,widget,metadata,stock["scale_16_16"])
    def replay(label):
        case={**stock,"text":label}
        fixture,windows,*_=lens.paragraph(data,font,case,parameters)
        actual=BeforeDevice(data,fixture,windows)
        ctx,reg,target,_=actual.context()
        actual.font_aux(ctx,reg)
        actual.select_surface(*style["expanded_renderer_size"])
        actual.create_glyph_handle(reg)
        image=actual.image(*style["expanded_renderer_size"])
        glyph=actual.route_glyph(font,label)
        words=bytes().join(struct.pack("<I",int(w,16)) for w in image["queued_words"])
        return words,{"caption":label,"queued_clear_word_count":len(words)//4,
                      "queued_clear_sha256":hashlib.sha256(words).hexdigest(),
                      "separate_glyph_route":glyph,
                      "device_boundary":image["independent_captured_submission"],
                      "sentinel_sha256":image["unchanged_pixels_sha256"]}

    a, stock_run = replay(stock["text"])
    b, custom_run = replay("D3VO.RU")
    lens.assert_equal(a, b, "queued clear-only words")
    lens.assert_equal(len(a), 59 * 4, "queued clear-only byte count")
    for run, unit, offset in ((stock_run, 0x041E, "0x00018225"), (custom_run, 0x0044, "0x00001C41")):
        route = run["separate_glyph_route"]
        lens.assert_equal(route["text_unit"], unit, "native first glyph text unit")
        lens.assert_equal(route["hif_offset"], offset, "native first glyph HIF offset")
        lens.assert_equal(route["openvg_entry"]["rom"], "0x915CFC66", "native stop")
    lens.assert_equal(stock_run["sentinel_sha256"], custom_run["sentinel_sha256"], "unchanged pixel sentinel")
    print(json.dumps({"same_pre_device_clear_words": True,
                      "different_native_first_glyph_selectors": True,
                      "stock": stock_run, "custom": custom_run},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(f"usage: {sys.argv[0]} path/to/b860_102.bin")
    main()
