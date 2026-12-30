"""Accept observed decoded frame boundaries against a declared source clock.

Counts only: does not prove source audio identity, waveform quality or rendering.
"""
import argparse
import json
from pathlib import Path

MAX_BLOCKS = 100_000
MAX_FRAMES = 2**53-1

def integer(value, minimum, maximum, name):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError(f"invalid {name}")
    return value

def reconcile(contract, observed):
    if not isinstance(contract,dict) or set(contract)!={"source_rate","output_rate","source_frames"}:
        raise ValueError("invalid contract fields")
    a=integer(contract["source_rate"],8000,192000,"source_rate")
    b=integer(contract["output_rate"],8000,192000,"output_rate")
    widths=contract["source_frames"]
    if not isinstance(widths,list) or not 1<=len(widths)<=MAX_BLOCKS:
        raise ValueError("invalid source block roster")
    for n in widths:integer(n,1,MAX_FRAMES,"source frame count")
    total = sum(widths)
    if total>MAX_FRAMES or total*b//a>MAX_FRAMES:
        raise ValueError("clock exceeds safe frame budget")
    if not isinstance(observed,list) or len(observed)!=len(widths):
        raise ValueError("observation roster mismatch")
    source_total=observed_total=0
    discrepancies=[]
    mismatch_count=0
    for i,(n,r) in enumerate(zip(widths,observed)):
        if not isinstance(r,dict) or set(r)!={"ordinal","decoded_frames"}:
            raise ValueError("invalid observation fields")
        if type(r["ordinal"]) is not int or r["ordinal"]!=i:
            raise ValueError("observation ordinal mismatch")
        k=integer(r["decoded_frames"],0,MAX_FRAMES,"decoded frame count")
        source_total+=n;observed_total+=k
        if observed_total>MAX_FRAMES:raise ValueError("observed clock exceeds budget")
        expected=source_total*b//a
        error=observed_total-expected
        if error:
            mismatch_count += 1
            # Only the first sixteen details are part of the public receipt.
            if len(discrepancies) < 16:
                discrepancies.append({"ordinal":i,"expected_end":expected,
                    "observed_end":observed_total,"delta_frames":error})
    ideal=source_total*b//a
    return {"matched":not mismatch_count,"source_frames":source_total,
        "expected_output_frames":ideal,"observed_output_frames":observed_total,
        "final_delta_frames":observed_total-ideal,
        "mismatched_boundaries":mismatch_count,"first_discrepancies":discrepancies}

def read_json(path):
    with Path(path).open("rb") as f:data=f.read(8*1024*1024+1)
    if len(data)>8*1024*1024:raise ValueError("JSON exceeds budget")
    def pairs(items):
        r={}
        for key,value in items:
            if key in r:raise ValueError("duplicate JSON field")
            r[key]=value
        return r
    return json.loads(data,object_pairs_hook=pairs)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("contract");p.add_argument("observations");a=p.parse_args()
    try:r=reconcile(read_json(a.contract),read_json(a.observations))
    except (ValueError,OSError,UnicodeError,RecursionError) as exc:p.exit(2,f"invalid input: {exc}\n")
    print(json.dumps(r,indent=2));return 0 if r["matched"] else 1
if __name__=="__main__":raise SystemExit(main())
