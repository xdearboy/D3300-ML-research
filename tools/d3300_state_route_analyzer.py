#!/usr/bin/env python3
"""Expand the verified 0x005A TBB and deduplicate its route targets."""
from __future__ import annotations
import argparse, hashlib, json, struct
from pathlib import Path

BASE=0x90020000
SHA256="c7eb89f1a8e699fdd92c907989682d6d8746a46648436137cbd7e138f9afc3ff"
TABLE=0x9025224C
COUNT=14
RAM_IMAGE_SOURCE=0x916A73A0
RAM_IMAGE_DEST=0x1011D420

def raw(data,address,size): return data[address-BASE:address-BASE+size]

def thumb_bl_target(address:int,data:bytes)->int:
    first,second=struct.unpack("<HH",raw(data,address,4));sign=(first>>10)&1
    i1=1^(((second>>13)&1)^sign);i2=1^(((second>>11)&1)^sign)
    delta=(sign<<24)|(i1<<23)|(i2<<22)|((first&0x3ff)<<12)|((second&0x7ff)<<1)
    if sign:delta-=1<<25
    return address+4+delta

def predicate_registry(data:bytes,seed:int)->dict:
    def valid(address:int)->bool:
        function,reserved=struct.unpack("<II",raw(data,address,8))
        return 0x90020001<=function<=0x916FFFFF and function&1==1 and reserved==0
    start=seed
    while valid(start-8): start-=8
    end=seed
    while valid(end): end+=8
    ram_start=RAM_IMAGE_DEST+(start-RAM_IMAGE_SOURCE)
    return {"rom_start":f"0x{start:08X}","rom_end_exclusive":f"0x{end:08X}",
            "ram_start":f"0x{ram_start:08X}","entry_count":(end-start)//8,"stride":8}

def analyze(data:bytes)->dict:
    entries=list(raw(data,TABLE,COUNT))
    routes=[TABLE+2*x for x in entries]
    clusters=[]
    for target in sorted(set(routes)):
        states=[i for i,value in enumerate(routes) if value==target]
        # Both verified targets contain a Thumb-2 MOVW r1,#imm at +8.
        hw1,hw2=struct.unpack("<HH",raw(data,target+8,4))
        imm4=hw1&0xF; i=(hw1>>10)&1; imm3=(hw2>>12)&7; imm8=hw2&0xFF
        immediate=(imm4<<12)|(i<<11)|(imm3<<8)|imm8
        clusters.append({"target":f"0x{target:08X}","states":states,
                         "next_property_id":f"0x{immediate:04X}",
                         "movw_encoding":f"{hw1:04x}{hw2:04x}"})
    secondary = {
        "selector": "0x9025401A..0x90254050",
        "property_ids": ["0x031E", "0x031F"],
        "merge": "0x90254056",
        "terminal_check": "0x90254064 cmp r0, #1",
        "evidence_match": raw(data,0x9025403C,30).hex() ==
            "2068042201ab40f21e31076805e02068042201ab40f21f3107682046b847",
    }
    registry_source=0x916B0420
    registry_ram=RAM_IMAGE_DEST+(registry_source-RAM_IMAGE_SOURCE)
    words=struct.unpack("<IIII",raw(data,registry_source,16))
    registry={"rom_source":f"0x{registry_source:08X}",
              "ram_destination":f"0x{registry_ram:08X}",
              "stride":8,
              "entries":[
                  {"ram_address":f"0x{registry_ram:08X}","function":f"0x{words[0]:08X}","second_word":words[1]},
                  {"ram_address":f"0x{registry_ram+8:08X}","function":f"0x{words[2]:08X}","second_word":words[3]},
              ],
              "meaning":"unproven static-initialized function table"}
    registry["containing_registry"]=predicate_registry(data,registry_source)
    registry["selected_indices"]=[(registry_source-int(registry["containing_registry"]["rom_start"],16))//8,
                                  (registry_source-int(registry["containing_registry"]["rom_start"],16))//8+1]
    registry["dispatcher"]={
        "address":"0x90251A1E",
        "table_literal":"0x90251E10",
        "evidence_match":raw(data,0x90251A1E,26).hex()==
            "fc4a02ebc10352f831105a68d30700eb620001d0026851580847",
        "observed_contract":"r1 indexes 8-byte records; word0 is target/virtual offset; word1 packs this-adjustment and virtual flag",
        "mutation_safety":"unproven",
    }
    caller_sites=[0x90256DAC,0x90256DEC,0x9025860A,0x9025B976,0x9025B99A]
    registry["dispatcher"]["direct_callers"]=[f"0x{x:08X}" for x in caller_sites]
    registry["dispatcher"]["callers_match"]=all(thumb_bl_target(x,data)==0x90251A1E for x in caller_sites)
    registry["dispatcher"]["bounded_index_evidence"]={
        "loop_limit":123,
        "four_masked_loops_match":all(raw(data,x,18).hex().endswith("7b2c"+suffix)
            for x,suffix in ((0x90256DA8,"f3db"),(0x90256DE8,"f1db"),(0x90258606,"f3db"),(0x9025B972,"f3db"))),
        "direct_guard_match":raw(data,0x9025B98C,2).hex()=="7b29",
    }
    registry["dispatcher"]["selection_matrices"]=[
        {"literal":"0x90257108","base":"0x101000DC","storage":"runtime RAM","callers":["0x90256DAC","0x90256DEC"]},
        {"literal":"0x902589DC","base":"0x100F89B8","storage":"runtime RAM","callers":["0x9025860A"]},
        {"literal":"0x9025BC64","base":"0x9134D255","storage":"ROM","callers":["0x9025B976"]},
    ]
    registry["dispatcher"]["matrix_literals_match"]=(
        struct.unpack("<I",raw(data,0x90257108,4))[0]==0x101000DC
        and struct.unpack("<I",raw(data,0x902589DC,4))[0]==0x100F89B8
        and struct.unpack("<I",raw(data,0x9025BC64,4))[0]==0x9134D255)
    registry["dispatcher"]["matrix_contract"]="row stride 123; byte value 1 enables predicate evaluation"
    return {"sha256":hashlib.sha256(data).hexdigest(),"gate_property":"0x005A",
            "table":f"0x{TABLE:08X}","state_count":COUNT,
            "route_count":len(set(routes)),"routes":clusters,
            "independent_boolean_consumer":secondary,
            "initial_ram_table":registry,
            "semantic_warning":"route structure is proven; state and property names remain unknown"}

def verify(r:dict)->bool:
    return (r["sha256"]==SHA256 and r["state_count"]==14 and r["route_count"]==2
            and r["routes"][0]["states"]==[0,1,2,3]
            and r["routes"][0]["next_property_id"]=="0x031E"
            and r["routes"][1]["states"]==list(range(4,14))
            and r["routes"][1]["next_property_id"]=="0x031F"
            and r["independent_boolean_consumer"]["evidence_match"]
            and r["initial_ram_table"]["ram_destination"]=="0x101264A0"
            and [x["function"] for x in r["initial_ram_table"]["entries"]]
                ==["0x90253FF7","0x90252201"]
            and r["initial_ram_table"]["containing_registry"]["entry_count"]==123
            and r["initial_ram_table"]["selected_indices"]==[63,64]
            and r["initial_ram_table"]["dispatcher"]["evidence_match"]
            and r["initial_ram_table"]["dispatcher"]["callers_match"]
            and r["initial_ram_table"]["dispatcher"]["matrix_literals_match"]
            and all(r["initial_ram_table"]["dispatcher"]["bounded_index_evidence"].values())
            and all(x["second_word"]==0 for x in r["initial_ram_table"]["entries"]))

def main()->int:
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("firmware",type=Path);p.add_argument("--verify",action="store_true")
    a=p.parse_args();r=analyze(a.firmware.read_bytes())
    if a.verify and not verify(r):raise SystemExit("state-route anchors changed")
    print(json.dumps(r,indent=2));return 0

if __name__=="__main__":raise SystemExit(main())
