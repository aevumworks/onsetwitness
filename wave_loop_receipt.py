"""Read-only RIFF PCM16 integer-sample smpl loop declaration acceptance."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys
from wave_cue_receipt import chunks

LIMIT=32*1024*1024


def inspect(path):
    path=Path(path)
    if path.is_symlink() or not path.is_file():raise ValueError("ordinary local WAV required")
    with path.open("rb") as f:raw=f.read(LIMIT+1)
    if (len(raw)>LIMIT or len(raw)<12 or raw[:4]!=b"RIFF" or raw[8:12]!=b"WAVE"
        or int.from_bytes(raw[4:8],"little")+8!=len(raw)):
        raise ValueError("expected bounded complete RIFF WAVE")
    selected={}
    for kind,blob in chunks(raw[12:]):
        if kind==b"LIST" and blob[:4]==b"wavl":raise ValueError("segmented waveform outside scope")
        if kind in (b"fmt ",b"data",b"smpl"):
            if kind in selected:raise ValueError("duplicate required chunk")
            selected[kind]=blob
    fmt=selected.get(b"fmt ",b"");data=selected.get(b"data")
    if len(fmt)!=16:raise ValueError("simple PCM16 required")
    encoding,channels,rate,byte_rate,align,bits=struct.unpack("<HHIIHH",fmt)
    if (encoding!=1 or channels not in (1,2) or bits!=16 or not rate or
        align!=channels*2 or byte_rate!=rate*align or not data or len(data)%align):
        raise ValueError("simple mono/stereo PCM16 required")
    frames=len(data)//align
    sampler=None
    if b"smpl" in selected:
        blob=selected[b"smpl"]
        if len(blob)<36:raise ValueError("invalid smpl header")
        mfg,product,period,note,pitch,smpte,offset,count,extra=struct.unpack_from("<9I",blob)
        if count>64 or extra or len(blob)!=36+24*count or note>127 or not period or smpte or offset:
            raise ValueError("unsupported sampler declaration")
        loops=[];seen=set()
        for ident,kind,start,end,fraction,plays in struct.iter_unpack("<6I",blob[36:]):
            if ident in seen or kind not in (0,1,2) or not 0<=start<=end<frames or fraction:
                raise ValueError("unsupported or ambiguous integer loop")
            seen.add(ident)
            loops.append({"id":ident,"type":kind,"start_frame":start,"end_frame_inclusive":end,
                          "length_frames":end-start+1,"play_count":plays})
        sampler={"manufacturer":mfg,"product":product,"sample_period_ns":period,
                 "midi_unity_note":note,"midi_pitch_fraction":pitch,"loops":loops}
    return {"sample_rate":rate,"channels":channels,"sample_frames":frames,
            "pcm_sha256":hashlib.sha256(data).hexdigest(),"artifact_sha256":hashlib.sha256(raw).hexdigest(),
            "sampler":sampler}


def compare(approved,observed,pin=None):
    a=inspect(approved)
    if pin is not None and a["artifact_sha256"]!=pin:raise ValueError("approved WAV pin mismatch")
    if not a["sampler"] or not a["sampler"]["loops"]:raise ValueError("approved WAV must declare loops")
    b=inspect(observed)
    same_pcm=all(a[k]==b[k] for k in ("sample_rate","channels","sample_frames","pcm_sha256"))
    same_loop=a["sample_rate"]==b["sample_rate"] and a["sampler"]==b["sampler"]
    return {"matches":same_pcm and same_loop,"same_pcm":same_pcm,"same_sampler":same_loop,
            "expected":a,"received":b}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("approved",type=Path);p.add_argument("received",type=Path)
    p.add_argument("--require-approved-sha256")
    a=p.parse_args()
    try:r=compare(a.approved,a.received,a.require_approved_sha256)
    except (OSError,ValueError,struct.error):
        print("WAV loop evidence unavailable",file=sys.stderr);return 2
    print(json.dumps(r,sort_keys=True));return int(not r["matches"])


if __name__=="__main__":raise SystemExit(main())
