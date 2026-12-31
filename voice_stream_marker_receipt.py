"""Verify controlled nonmusical audio markers for selected-turn streaming and cancellation."""
import argparse
import hashlib
import io
import json
import struct
from pathlib import Path
import wave

MAX_FRAMES=2_000_000
MAX_BYTES=8*1024*1024

def bounded_name(s):
    if type(s) is not str or not 1<=len(s)<=128 or "\0" in s:raise ValueError("explicit bounded identifier")
    return s

def load_plan(c):
    if type(c) is not dict or set(c)!={"sample_rate","frames","owner","final_frame","cancel_frame","markers","required"}:raise ValueError("explicit marker plan")
    rate,n=c["sample_rate"],c["frames"]
    if type(rate) is not int or not 8000<=rate<=96000 or type(n) is not int or not 1<=n<=MAX_FRAMES:raise ValueError("bounded clock")
    owner=bounded_name(c["owner"]);final,cancel=c["final_frame"],c["cancel_frame"]
    if any(x is not None and (type(x) is not int or not 0<=x<=n) for x in (final,cancel)) or final is None and cancel is None:raise ValueError("explicit terminal clock")
    ms=c["markers"]
    if type(ms) is not list or not 1<=len(ms)<=32:raise ValueError("bounded marker roster")
    markers={};patterns=set();size=None
    for row in ms:
        if type(row) is not dict or set(row)!={"id","owner","kind","samples"}:raise ValueError("marker declaration")
        ident=bounded_name(row["id"]);who=bounded_name(row["owner"]);kind=row["kind"];samples=row["samples"]
        if ident in markers or kind not in ("progress","answer") or type(samples) is not list or not 16<=len(samples)<=128 or any(type(v) is not int or not -32768<=v<=32767 or v==0 for v in samples):
            raise ValueError("nonzero diagnostic samples and unique ids required")
        pcm=struct.pack("<"+"h"*len(samples),*samples)
        if pcm in patterns or (size is not None and size!=len(samples)):raise ValueError("distinct equal-length markers required")
        patterns.add(pcm);size=len(samples);markers[ident]=(who,kind,pcm)
    req=c["required"]
    if type(req) is not list or not req or any(type(i) is not str or i not in markers or markers[i][:2]!=(owner,"answer") for i in req) or len(set(req))!=len(req):
        raise ValueError("ordered selected-owner required answer roster")
    return markers,size

def wav(raw,c):
    if len(raw)>MAX_BYTES:raise ValueError("WAV bound")
    with wave.open(io.BytesIO(raw),"rb") as f:
        if (f.getnchannels(),f.getsampwidth(),f.getframerate(),f.getnframes(),f.getcomptype())!=(1,2,c["sample_rate"],c["frames"],"NONE"):raise ValueError("approved mono PCM16 clock required")
        data=f.readframes(c["frames"])
    if len(data)!=2*c["frames"]:raise ValueError("truncated PCM")
    return data

def review(c,raw):
    markers,size=load_plan(c);pcm=wav(raw,c);covered=bytearray(c["frames"]);events=[];counts={k:0 for k in markers}
    for ident,(owner,kind,pattern) in markers.items():
        pos=0
        while True:
            i=pcm.find(pattern,pos)
            if i<0:break
            pos=i+1
            if i%2:continue
            start=i//2;end=start+size
            if any(covered[start:end]):raise ValueError("overlapping marker evidence")
            covered[start:end]=b"\x01"*size;counts[ident]+=1
            events.append({"id":ident,"owner":owner,"kind":kind,"start":start,"end":end})
            if len(events)>4096:raise ValueError("event budget")
    events.sort(key=lambda e:e["start"])
    unknown=sum(not covered[i] and (pcm[2*i]!=0 or pcm[2*i+1]!=0) for i in range(c["frames"]))
    answers=[e for e in events if e["owner"]==c["owner"] and e["kind"]=="answer"]
    first=answers[0]["start"] if answers else None
    terminal=min(x for x in (c["final_frame"],c["cancel_frame"]) if x is not None)
    wrong=[e["id"] for e in events if e["owner"]!=c["owner"]]
    after=[e["id"] for e in events if c["cancel_frame"] is not None and e["end"]>c["cancel_frame"]]
    missing=[k for k in c["required"] if counts[k]==0]
    duplicates=[k for k,v in counts.items() if v>1]
    order=[e["id"] for e in answers if e["id"] in c["required"]]==c["required"]
    # A required answer marker must be completely observable before the terminal boundary,
    # not merely a first sample straddling the deadline.
    early=any(e["end"]<=terminal for e in answers)
    mode="no_answer_audio" if not answers else ("before_final" if c["final_frame"] is not None and early else "before_cancel" if early else "final_or_late_only")
    matched=early and not(wrong or after or missing or duplicates or unknown) and order
    return {"matched":matched,"classification":mode,"first_answer_frame":first,"terminal_frame":terminal,
        "wrong_owner":wrong,"after_cancel":after,"missing_required":missing,"duplicates":duplicates,"required_order_matches":order,
        "unknown_nonzero_frames":unknown,"events":events,"hardware_audio_measured":False}

def unique(pairs):
    result={}
    for k,v in pairs:
        if k in result:raise ValueError("duplicate plan key")
        result[k]=v
    return result

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("plan",type=Path);p.add_argument("wav",type=Path);p.add_argument("--require-plan-sha256",required=True);a=p.parse_args(argv)
    try:
        with a.plan.open("rb") as f:raw=f.read(1024*1024+1)
        if len(raw)>1024*1024 or hashlib.sha256(raw).hexdigest()!=a.require_plan_sha256:raise ValueError("plan pin")
        with a.wav.open("rb") as f:audio=f.read(MAX_BYTES+1)
        result=review(json.loads(raw,object_pairs_hook=unique),audio)
    except (OSError,ValueError,TypeError,KeyError,EOFError,struct.error,wave.Error) as exc:
        print(json.dumps({"status":"unavailable","reason":type(exc).__name__}));return 2
    print(json.dumps(result,sort_keys=True));return 0 if result["matched"] else 1
if __name__=="__main__":raise SystemExit(main())
