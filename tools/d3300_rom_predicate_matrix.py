#!/usr/bin/env python3
"""Summarize the static 1653x123 predicate-selection matrix."""
from __future__ import annotations
import argparse,collections,hashlib,json
from pathlib import Path

BASE=0x90020000; MATRIX=0x9134D255; ROWS=0x675; STRIDE=123
SHA256="c7eb89f1a8e699fdd92c907989682d6d8746a46648436137cbd7e138f9afc3ff"

def analyze(data:bytes)->dict:
    unique=collections.Counter();frequency=collections.Counter();nonzero=[];invalid=[]
    for row_index in range(ROWS):
        start=MATRIX-BASE+row_index*STRIDE;row=data[start:start+STRIDE]
        unique[hashlib.sha256(row).hexdigest()]+=1
        extra=sorted(set(row)-{0,1})
        if extra:invalid.append({"row":row_index,"values":extra})
        enabled=[i for i,value in enumerate(row) if value==1]
        if enabled:
            nonzero.append({"row":row_index,"enabled_count":len(enabled),"enabled_indices":enabled})
            frequency.update(enabled)
    never=[i for i in range(STRIDE) if i not in frequency]
    return {"sha256":hashlib.sha256(data).hexdigest(),"matrix":f"0x{MATRIX:08X}",
            "rows":ROWS,"stride":STRIDE,"matrix_size":ROWS*STRIDE,
            "unique_rows":len(unique),"zero_rows":ROWS-len(nonzero),"nonzero_rows":len(nonzero),
            "invalid_rows":invalid,"active_predicate_indices":len(frequency),
            "never_enabled_indices":never,
            "max_enabled_per_row":max(x["enabled_count"] for x in nonzero),
            "nonzero":nonzero,
            "boundary":"runtime RAM matrices are required for predicates absent from this ROM matrix"}

def verify(r:dict)->bool:
    return (r["sha256"]==SHA256 and r["rows"]==1653 and r["stride"]==123
            and r["matrix_size"]==203319 and r["unique_rows"]==92
            and r["zero_rows"]==1451 and r["nonzero_rows"]==202
            and not r["invalid_rows"] and r["active_predicate_indices"]==103
            and r["max_enabled_per_row"]==17
            and 63 in r["never_enabled_indices"] and 64 in r["never_enabled_indices"])

def main()->int:
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("firmware",type=Path);p.add_argument("--verify",action="store_true")
    a=p.parse_args();r=analyze(a.firmware.read_bytes())
    if a.verify and not verify(r):raise SystemExit("ROM predicate matrix changed")
    print(json.dumps(r,indent=2));return 0
if __name__=="__main__":raise SystemExit(main())
