"""Compare simple RIFF PCM16 mono cue IDs, sample offsets and UTF-8 labels."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys

MAX_BYTES=32*1024*1024


def chunks(data):
    pos=0
    while pos<len(data):
        if len(data)-pos<8:raise ValueError("incomplete chunk")
        name,size=struct.unpack_from("<4sI",data,pos)
        start=pos+8;end=start+size;pos=end+(size&1)
        if pos>len(data):raise ValueError("truncated or unpadded chunk")
        yield name,data[start:end]


def inspect(path):
    with Path(path).open("rb") as f:
        raw=f.read(MAX_BYTES+1)
    if (len(raw)>MAX_BYTES or len(raw)<12 or raw[:4]!=b"RIFF" or raw[8:12]!=b"WAVE"
        or int.from_bytes(raw[4:8],"little")+8!=len(raw)):
        raise ValueError("expected complete bounded RIFF/WAVE")
    selected={};labels={};adtl=False
    for kind,blob in chunks(raw[12:]):
        if kind in (b"fmt ",b"data",b"cue "):
            if kind in selected:raise ValueError("duplicate required chunk")
            selected[kind]=blob
        if kind==b"LIST":
            if len(blob)<4:raise ValueError("invalid LIST")
            if blob[:4]==b"adtl":
                if adtl:raise ValueError("ambiguous adtl lists")
                adtl=True
                for sub,entry in chunks(blob[4:]):
                    if sub!=b"labl" or len(entry)<5 or not entry.endswith(b"\0") or b"\0" in entry[4:-1]:
                        raise ValueError("only explicit NUL-terminated UTF-8 labels supported")
                    key=int.from_bytes(entry[:4],"little")
                    if key in labels:raise ValueError("duplicate cue label")
                    labels[key]=entry[4:-1].decode("utf-8","strict")
    fmt=selected.get(b"fmt ",b"")
    if len(fmt)!=16:raise ValueError("simple PCM format only")
    encoding,channels,rate,byte_rate,align,bits=struct.unpack("<HHIIHH",fmt)
    data=selected.get(b"data")
    if (encoding,channels,align,bits)!=(1,1,2,16) or not rate or byte_rate!=rate*2 or data is None or len(data)%2:
        raise ValueError("simple mono PCM16 only")
    frames=len(data)//2
    points={}
    if b"cue " in selected:
        blob=selected[b"cue "]
        if len(blob)<4:raise ValueError("invalid cue chunk")
        count=int.from_bytes(blob[:4],"little")
        if count>10000 or len(blob)!=4+24*count:raise ValueError("invalid cue count")
        for id,position,target,chunk_start,block_start,offset in struct.iter_unpack("<II4sIII",blob[4:]):
            if id in points or target!=b"data" or chunk_start or block_start or position!=offset or not 0<=offset<frames:
                raise ValueError("unsupported or ambiguous cue placement")
            points[id]={"sample_offset":offset,"label":labels.get(id)}
    if labels.keys()-points.keys():raise ValueError("orphan label")
    return {"sample_rate":rate,"sample_frames":frames,"pcm_sha256":hashlib.sha256(data).hexdigest(),
            "cues":{str(i):points[i] for i in sorted(points)}}


def compare(reference,received):
    a,b=inspect(reference),inspect(received)
    if not a["cues"]:raise ValueError("approved WAV must declare cues")
    keys=a["cues"].keys();actual=b["cues"].keys()
    changed=[{"id":k,"expected":a["cues"][k],"received":b["cues"][k]}
             for k in sorted(keys & actual) if a["cues"][k]!=b["cues"][k]]
    same_rate=a["sample_rate"]==b["sample_rate"]
    same_pcm=same_rate and a["sample_frames"]==b["sample_frames"] and a["pcm_sha256"]==b["pcm_sha256"]
    same_cues=same_rate and keys==actual and not changed
    return {"scope":"mono_pcm16_cue_and_label_receipt","matches":same_pcm and same_cues,
            "same_pcm":same_pcm,"same_cues":same_cues,"expected":a,"received":b,
            "missing_ids":sorted(keys-actual),"added_ids":sorted(actual-keys),"changed":changed}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("reference",type=Path);p.add_argument("received",type=Path);a=p.parse_args()
    try:
        r=compare(a.reference,a.received)
    except (OSError,ValueError,struct.error) as exc:
        print(f"cue review unavailable: {exc}",file=sys.stderr);return 2
    print(json.dumps(r,indent=2,ensure_ascii=False))
    return 0 if r["matches"] else 1


if __name__=="__main__":
    raise SystemExit(main())
