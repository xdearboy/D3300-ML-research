#!/usr/bin/env python3
"""Inventory property-query syntax in the 123-entry predicate registry."""
from __future__ import annotations
import argparse,collections,hashlib,json,struct
from pathlib import Path

BASE=0x90020000; SOURCE=0x916B0228; COUNT=123
QUERY_HELPER=0x9025214E
SHA256="c7eb89f1a8e699fdd92c907989682d6d8746a46648436137cbd7e138f9afc3ff"

def halfword(data,address): return struct.unpack_from("<H",data,address-BASE)[0]
def immediate(data,address):
    h1=halfword(data,address);h2=halfword(data,address+2)
    if h1&0xFF00==0x2100:return h1&0xFF,2
    if (h1&0xFBF0)==0xF240 and ((h2>>8)&0xF)==1:
        return ((h1&15)<<12)|(((h1>>10)&1)<<11)|(((h2>>12)&7)<<8)|(h2&255),4
    return None

def thumb_branch_target(data,address):
    first,second=struct.unpack_from("<HH",data,address-BASE);sign=(first>>10)&1
    i1=1^(((second>>13)&1)^sign);i2=1^(((second>>11)&1)^sign)
    delta=(sign<<24)|(i1<<23)|(i2<<22)|((first&0x3ff)<<12)|((second&0x7ff)<<1)
    if sign:delta-=1<<25
    return address+4+delta

def function_spans(data):
    """Bound registry entries before adjacent helper prologues when observable."""
    functions=[struct.unpack_from("<I",data,SOURCE-BASE+i*8)[0]&~1 for i in range(COUNT)]
    ordered=sorted(functions)
    next_function={a:(ordered[i+1] if i+1<len(ordered) else a+256) for i,a in enumerate(ordered)}
    spans=[]
    for function in functions:
        upper=min(next_function[function],function+256);terminal=False;end=upper
        for address in range(function+2,upper-1,2):
            h1=halfword(data,address)
            prologue=(h1&0xFF00)==0xB500 or h1==0xE92D
            if terminal and prologue:
                end=address;break
            if (h1&0xFF00)==0xBD00 or h1==0x4770:
                terminal=True
            elif h1&0xF800==0xE000:
                delta=(h1&0x7FF)<<1
                if delta&0x800:delta-=0x1000
                target=address+4+delta
                if target<function or target>=upper:terminal=True
            elif address+3<upper and h1&0xF800==0xF000:
                h2=halfword(data,address+2)
                if h2&0xD000==0x9000:
                    target=thumb_branch_target(data,address)
                    if target<function or target>=upper:terminal=True
        spans.append((function,end))
    return spans

def analyze(data:bytes)->dict:
    records=[];counts=collections.Counter()
    spans=function_spans(data)
    for index,(function,end) in enumerate(spans):
        ids=set()
        for address in range(function,end-3,2):
            decoded=immediate(data,address)
            if decoded is None:continue
            value,size=decoded
            sites=range(address+size,min(address+24,end-3),2)
            # An indirect BLX is syntactic; a direct call to the observed query
            # wrapper is stronger structural evidence, but neither names a property.
            if any((halfword(data,site)&0xFF87==0x4780) or
                   ((halfword(data,site)&0xF800)==0xF000 and
                    (halfword(data,site+2)&0xD000)==0xD000 and
                    thumb_branch_target(data,site)==QUERY_HELPER) for site in sites):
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
    return (r["sha256"]==SHA256 and r["entry_count"]==123 and r["functions_with_candidates"]==104
            and r["unique_candidate_ids"]==77 and counts.get("0x005A")==25 and counts.get("0x005C")==11)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("firmware",type=Path);p.add_argument("--verify",action="store_true")
    a=p.parse_args();r=analyze(a.firmware.read_bytes())
    if a.verify and not verify(r):raise SystemExit("predicate-registry inventory changed")
    print(json.dumps(r,indent=2));return 0
if __name__=="__main__":raise SystemExit(main())
