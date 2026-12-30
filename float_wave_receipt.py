"""Preflight nonfinite and over-unity IEEE float WAV samples before integer conversion."""
import argparse
import json
from pathlib import Path
import struct

MAX_BYTES=64*1024*1024
FLOAT_GUID=bytes.fromhex("0300000000001000800000aa00389b71")


def read_float_wave(raw):
    if not isinstance(raw,bytes) or not 12<=len(raw)<=MAX_BYTES or raw[:4]!=b"RIFF" or raw[8:12]!=b"WAVE":
        raise ValueError("expected bounded little-endian RIFF/WAVE")
    if 8+struct.unpack_from("<I",raw,4)[0]!=len(raw):
        raise ValueError("RIFF extent mismatch")
    pos=12;fmt=None;data=None;fact=None;chunks=0
    while pos<len(raw):
        chunks+=1
        if chunks>10000 or len(raw)-pos<8:raise ValueError("invalid RIFF chunk inventory")
        tag,size=struct.unpack_from("<4sI",raw,pos);start=pos+8
        end=start+size;pos=end+(size&1)
        if pos>len(raw):raise ValueError("truncated RIFF chunk")
        if tag==b"fmt ":
            if fmt is not None or size not in (16,18,40):raise ValueError("ambiguous/unsupported fmt")
            fmt=raw[start:end]
        elif tag==b"data":
            if data is not None or fmt is None:raise ValueError("ambiguous data")
            data=memoryview(raw)[start:end]
        elif tag==b"fact":
            if fact is not None or size!=4:raise ValueError("unsupported fact declaration")
            fact=struct.unpack_from("<I",raw,start)[0]
    if fmt is None or data is None:raise ValueError("missing fmt/data")
    kind,channels,rate,byte_rate,align,bits=struct.unpack_from("<HHIIHH",fmt)
    if channels not in (1,2) or bits not in (32,64) or not 8000<=rate<=192000 or align!=channels*(bits//8) or byte_rate!=rate*align:
        raise ValueError("inconsistent float format")
    if kind==3:
        if len(fmt) not in (16,18) or (len(fmt)==18 and struct.unpack_from("<H",fmt,16)[0]!=0):
            raise ValueError("unsupported IEEE float format")
    elif kind==65534:
        if len(fmt)!=40:raise ValueError("invalid extensible format")
        extra,valid,_mask=struct.unpack_from("<HHI",fmt,16)
        if extra!=22 or valid!=bits or fmt[24:]!=FLOAT_GUID:
            raise ValueError("not a full-width IEEE float subtype")
    else:raise ValueError("unsupported WAV format")
    if not len(data) or len(data)%align:raise ValueError("incomplete float frames")
    frames=len(data)//align
    if fact is not None and fact!=frames:raise ValueError("fact count mismatch")
    return bits,channels,rate,data


def audit(raw):
    bits,channels,rate,data=read_float_wave(raw)
    frames=len(data)//(channels*(bits//8))
    mantissa=23 if bits==32 else 52
    exponent=(1<<(bits-mantissa-1))-1
    exp_mask=exponent<<mantissa;fraction_mask=(1<<mantissa)-1
    sign_mask=1<<(bits-1);unity=(exponent//2)<<mantissa
    counters={name:0 for name in ("nan","positive_infinity","negative_infinity",
                                  "finite_over_unity","negative_zero","subnormal")}
    first={}
    word_bytes=bits//8
    zero_block=bytes(65536)
    # All positive-zero words have no reported category. Check whole
    # aligned byte blocks first, keeping the exact raw-word classifier
    # for every block containing any nonzero byte (including signed zero).
    for offset in range(0,len(data),len(zero_block)):
        block=data[offset:offset+len(zero_block)]
        if block.tobytes()==zero_block[:len(block)]:
            continue
        for i,(word,) in enumerate(struct.iter_unpack("<I" if bits==32 else "<Q",block),offset//word_bytes):
            magnitude=word&(sign_mask-1)
            cat=None
            if magnitude&exp_mask==exp_mask:
                cat="nan" if magnitude&fraction_mask else ("negative_infinity" if word&sign_mask else "positive_infinity")
            elif magnitude>unity:cat="finite_over_unity"
            elif word==sign_mask:cat="negative_zero"
            elif magnitude and magnitude&exp_mask==0:cat="subnormal"
            if cat:
                counters[cat]+=1
                if cat not in first:first[cat]={"frame_zero_based":i//channels,"channel_zero_based":i%channels}
    nonfinite=sum(counters[n] for n in ("nan","positive_infinity","negative_infinity"))
    return {"format_bits":bits,"channels":channels,"sample_rate":rate,"frames":frames,
            "samples":frames*channels,"nonfinite_samples":nonfinite,"categories":counters,
            "first_occurrence":first}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("wav",type=Path)
    p.add_argument("--require-within-unity",action="store_true")
    a=p.parse_args()
    try:
        if not a.wav.is_file():raise ValueError("expected local regular file")
        with a.wav.open("rb") as f:r=audit(f.read(MAX_BYTES+1))
    except (OSError,ValueError,struct.error):
        p.exit(2,"float WAV evidence unavailable\n")
    result={**r,"require_within_unity":a.require_within_unity,
            "matched":not(r["nonfinite_samples"] or (a.require_within_unity and r["categories"]["finite_over_unity"]))}
    print(json.dumps(result,sort_keys=True))
    return int(not result["matched"])


if __name__=="__main__":raise SystemExit(main())
