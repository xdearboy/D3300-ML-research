#!/usr/bin/env python3
"""Inventory property-query syntax in the 123-entry predicate registry."""
from __future__ import annotations
import argparse,collections,hashlib,json,struct
from pathlib import Path

BASE=0x90020000; SOURCE=0x916B0228; COUNT=123
SHA256="c7eb89f1a8e699fdd92c907989682d6d8746a46648436137cbd7e138f9afc3ff"

def halfword(data,address): return struct.unpack_from("<H",data,address-BASE)[0]
def immediate(data,address):
    h1=halfword(data,address);h2=halfword(data,address+2)
    if h1&0xFF00==0x2100:return h1&0xFF,2
    if (h1&0xFBF0)==0xF240 and ((h2>>8)&0xF)==1:
        return ((h1&15)<<12)|(((h1>>10)&1)<<11)|(((h2>>12)&7)<<8)|(h2&255),4
    return None

def analyze(data:bytes)->dict:
    functions=[struct.unpack_from("<I",data,SOURCE-BASE+i*8)[0]&~1 for i in range(COUNT)]
    ordered=sorted(functions); next_function={a:(ordered[i+1] if i+1<len(ordered) else a+256) for i,a in enumerate(ordered)}
    records=[];counts=collections.Counter()
    for index,function in enumerate(functions):
        end=min(next_function[function],function+256); ids=set()
        for address in range(function,end-3,2):
            decoded=immediate(data,address)
            if decoded is None:continue
            value,size=decoded
            # A nearby indirect BLX is a useful query-shape filter, not semantic proof.
            if any(halfword(data,site)&0xFF87==0x4780 for site in range(address+size,min(address+20,end-1),2)):
                ids.add(value)
        if ids:
            records.append({"index":index,"function":f"0x{function|1:08X}","candidate_ids":[f"0x{x:04X}" for x in sorted(ids)]})
            counts.update(ids)
    return {"sha256":hashlib.sha256(data).hexdigest(),"registry_source":f"0x{SOURCE:08X}",
            "entry_count":COUNT,"functions_with_candidates":len(records),
            "unique_candidate_ids":len(counts),
            "top_counts":[{"property_id":f"0x{k:04X}","functions":v} for k,v in counts.most_common()],
            "records":records,
            "warning":"syntactic query candidates only; shared branches and non-property virtual calls can be missed or included"}

def verify(r):
    counts={x["property_id"]:x["functions"] for x in r["top_counts"]}
    return (r["sha256"]==SHA256 and r["entry_count"]==123 and r["functions_with_candidates"]==102
            and r["unique_candidate_ids"]==74 and counts.get("0x005A")==25 and counts.get("0x005C")==11)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("firmware",type=Path);p.add_argument("--verify",action="store_true")
    a=p.parse_args();r=analyze(a.firmware.read_bytes())
    if a.verify and not verify(r):raise SystemExit("predicate-registry inventory changed")
    print(json.dumps(r,indent=2));return 0
if __name__=="__main__":raise SystemExit(main())
