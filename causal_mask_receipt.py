"""Review causal-stride mask geometry for independently approved prefix lengths."""
import argparse
import hashlib
import json
from pathlib import Path
import re

MAX_BYTES=4*1024*1024
ID=re.compile(r"[A-Za-z0-9_-]{1,80}\Z")
def sha(raw):return hashlib.sha256(raw).hexdigest()
def pairs(items):
    result={}
    for k,v in items:
        if k in result:raise ValueError("duplicate member")
        result[k]=v
    return result
def read(path):
    with path.open("rb") as f:return f.read(MAX_BYTES+1)
def decode(raw):
    if len(raw)>MAX_BYTES:raise ValueError("byte budget")
    return json.loads(raw.decode("utf8"),object_pairs_hook=pairs)
def integer(n,lo,hi):return type(n)==int and lo<=n<=hi
def expected(plan):
    if not isinstance(plan,dict) or set(plan)!={"padded_frames","stages","samples"} or not integer(plan["padded_frames"],1,65536):
        raise ValueError("explicit padded input geometry")
    stages=plan["stages"];samples=plan["samples"]
    if not isinstance(stages,list) or not 1<=len(stages)<=8 or not isinstance(samples,list) or not 1<=len(samples)<=64:
        raise ValueError("bounded sample/stage roster")
    for s in stages:
        if not isinstance(s,dict) or set(s)!={"kernel","stride"} or not integer(s["kernel"],1,256) or not integer(s["stride"],1,256):
            raise ValueError("unit-dilation causal left-padded convolution required")
    result={}
    for row in samples:
        if (not isinstance(row,dict) or set(row)!={"id","input_frames"} or not isinstance(row["id"],str)
            or not ID.fullmatch(row["id"]) or row["id"] in result or not integer(row["input_frames"],0,plan["padded_frames"])):
            raise ValueError("unique sample prefix length")
        padded=plan["padded_frames"];valid=row["input_frames"];masks=[]
        for s in stages:
            step=s["stride"];padded=(padded+step-1)//step;valid=(valid+step-1)//step
            masks.append((padded,valid))
        result[row["id"]]=masks
    return result

def review(plan_raw,observed_raw,pin):
    if sha(plan_raw)!=pin:raise ValueError("independent plan pin")
    targets=expected(decode(plan_raw));obs=decode(observed_raw)
    if not isinstance(obs,dict) or set(obs)!={"samples"} or not isinstance(obs["samples"],list) or len(obs["samples"])>64:
        raise ValueError("observation roster")
    by_id={}
    for row in obs["samples"]:
        if (not isinstance(row,dict) or set(row)!={"id","stage_masks"} or not isinstance(row["id"],str) or not ID.fullmatch(row["id"]) or row["id"] in by_id
            or not isinstance(row["stage_masks"],list) or not 1<=len(row["stage_masks"])<=8):raise ValueError("observation identity")
        for bits in row["stage_masks"]:
            if not isinstance(bits,str) or len(bits)>65536 or set(bits)-{"0","1"}:raise ValueError("binary mask required")
        by_id[row["id"]]=row["stage_masks"]
    differences=[];missing=[]
    for ordinal,(key,wanted) in enumerate(targets.items()):
        if key not in by_id:missing.append(ordinal);continue
        masks=by_id[key]
        if len(masks)!=len(wanted):raise ValueError("stage roster mismatch")
        for stage,((padded,valid),bits) in enumerate(zip(wanted,masks)):
            if len(bits)!=padded or bits!="1"*valid+"0"*(padded-valid):
                differences.append({"sample_ordinal":ordinal,"stage":stage+1,
                   "expected_length":padded,"observed_length":len(bits),"expected_active":valid,"observed_active":bits.count("1"),
                   "active_in_padding":bits[valid:].count("1"),"missing_valid":valid-bits[:valid].count("1")})
    extra=len(by_id.keys()-targets.keys())
    return {"matched":not(missing or differences or extra),"plan_sha256":pin,"observation_sha256":sha(observed_raw),
            "missing_samples":missing,"unexpected_samples":extra,"different_stages":differences,
            "scope":"contiguous right-padding mask geometry, unit dilation, causal left pad, no model or numerical output claim"}
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("plan",type=Path);p.add_argument("observed",type=Path)
    p.add_argument("--require-plan-sha256",required=True);a=p.parse_args()
    try:r=review(read(a.plan),read(a.observed),a.require_plan_sha256)
    except (ValueError,TypeError,KeyError,OSError,RecursionError):p.exit(2,"mask evidence unavailable\n")
    print(json.dumps(r,sort_keys=True));return int(not r["matched"])
if __name__=="__main__":raise SystemExit(main())
