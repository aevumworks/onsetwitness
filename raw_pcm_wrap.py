"""Wrap explicitly declared raw PCM in RIFF/WAVE without resampling."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import struct
import sys
import wave

LIMIT=16*1024*1024
WIDTH={"PCM_U8":1,"PCM_S8":1,"PCM_16":2,"PCM_24":3,"PCM_32":4}

def unique(pairs):
    result={}
    for key,value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key]=value
    return result

def wrap(raw,rate,channels,encoding,endian):
    if type(rate) is not int or not 1<=rate<=384000 or type(channels) is not int or not 1<=channels<=2:
        raise ValueError("sample-rate or channel budget")
    if not isinstance(encoding,str) or encoding not in WIDTH or endian not in ("little","big"):
        raise ValueError("explicit PCM encoding and byte order required")
    width=WIDTH[encoding]
    align=width*channels
    if not raw or len(raw)>LIMIT or len(raw)%align:
        raise ValueError("raw bytes must contain complete nonempty frames")
    if encoding=="PCM_S8":
        pcm=bytes(value^128 for value in raw)
    elif endian=="big" and width>1:
        swapped=bytearray(len(raw))
        for i in range(width):
            swapped[i::width]=raw[width-i-1::width]
        pcm=bytes(swapped)
    else:
        pcm=raw
    fmt=struct.pack("<HHIIHH",1,channels,rate,rate*align,align,8*width)
    data=b"data"+struct.pack("<I",len(pcm))+pcm+(b"\0" if len(pcm)%2 else b"")
    body=b"WAVEfmt "+struct.pack("<I",len(fmt))+fmt+data
    encoded=b"RIFF"+struct.pack("<I",len(body))+body
    # Independent standard wave decoder checks logical data length, including
    # the last byte of a one-channel odd-length 8-bit file.
    with wave.open(io.BytesIO(encoded),"rb") as w:
        if (w.getframerate(),w.getnchannels(),w.getsampwidth(),w.getnframes(),w.readframes(w.getnframes()))!=(rate,channels,width,len(raw)//align,pcm):
            raise ValueError("generated wave readback disagrees")
    return encoded

def read(path,limit):
    with path.open("rb") as stream:
        raw=stream.read(limit+1)
    if len(raw)>limit:
        raise ValueError("file budget")
    return raw

def main(args=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("raw",type=Path)
    p.add_argument("plan",type=Path)
    p.add_argument("output",type=Path)
    p.add_argument("--plan-sha256",required=True)
    a=p.parse_args(args)
    try:
        plan_bytes=read(a.plan,65536)
        if hashlib.sha256(plan_bytes).hexdigest()!=a.plan_sha256:
            raise ValueError("plan digest")
        plan=json.loads(plan_bytes,object_pairs_hook=unique)
        if not isinstance(plan,dict) or set(plan)!={"rate","channels","encoding","endian","source_sha256"}:
            raise ValueError("plan shape")
        raw=read(a.raw,LIMIT)
        if hashlib.sha256(raw).hexdigest()!=plan["source_sha256"]:
            raise ValueError("source digest")
        output=wrap(raw,plan["rate"],plan["channels"],plan["encoding"],plan["endian"])
        with a.output.open("xb") as stream:
            stream.write(output)
        if read(a.output,LIMIT+64)!=output:
            raise ValueError("output readback")
        print(json.dumps({"source_sha256":plan["source_sha256"],"wave_sha256":hashlib.sha256(output).hexdigest(),"frames":len(raw)//(WIDTH[plan["encoding"]]*plan["channels"])}))
        return 0
    except (OSError,ValueError,TypeError,RecursionError,struct.error) as exc:
        print(json.dumps({"unavailable":str(exc)}))
        return 2
if __name__=="__main__":
    sys.exit(main())
