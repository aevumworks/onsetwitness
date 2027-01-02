"""Produce and review a bounded, role-bound ZIP of exact mono PCM16 stems."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import struct
import subprocess
import tempfile
import wave
import zipfile
from wave_channel_roster import LIMIT, read, review

def digest(raw):
    return hashlib.sha256(raw).hexdigest()

def unique(items):
    result={}
    for k,v in items:
        if k in result:raise ValueError("duplicate key")
        result[k]=v
    return result

def contract(source, approval, pin):
    if digest(approval)!=pin:raise ValueError("approval pin mismatch")
    plan=json.loads(approval,object_pairs_hook=unique)
    if type(plan) is not dict or set(plan)!={"source_sha256","roster"} or digest(source)!=plan["source_sha256"]:
        raise ValueError("source pin mismatch")
    if not review(source,plan["roster"])["accepted"]:raise ValueError("source role mismatch")
    return plan

def mono(raw, rate, frames):
    if len(raw)<12 or raw[:4]!=b"RIFF" or raw[8:12]!=b"WAVE" or struct.unpack_from("<I",raw,4)[0]+8!=len(raw):
        raise ValueError("wrong mono RIFF extent")
    pos=12;seen=set();chunks=0
    while pos<len(raw):
        chunks+=1
        if chunks>10000 or len(raw)-pos<8:raise ValueError("truncated mono chunk")
        tag,size=struct.unpack_from("<4sI",raw,pos);start=pos+8;pos=start+size+(size%2)
        if pos>len(raw):raise ValueError("truncated mono chunk")
        if tag in (b"fmt ",b"data"):
            if tag in seen:raise ValueError("duplicate mono format/data")
            if tag==b"fmt " and (size!=16 or struct.unpack("<HHIIHH",raw[start:start+16])!=(1,1,rate,rate*2,2,16)):
                raise ValueError("expected ordinary mono PCM16")
            if tag==b"data" and (b"fmt " not in seen or size!=frames*2):raise ValueError("wrong mono frame extent")
            seen.add(tag)
    if seen!={b"fmt ",b"data"}:raise ValueError("missing mono chunks")
    with wave.open(io.BytesIO(raw),"rb") as f:
        if (f.getnchannels(),f.getsampwidth(),f.getframerate(),f.getnframes())!=(1,2,rate,frames):
            raise ValueError("wrong mono metadata")
        return digest(f.readframes(frames))

def manifest(plan):
    return json.dumps(plan,sort_keys=True,separators=(",",":")).encode()

def verify(artifact, plan):
    roster=plan["roster"]; names={role+".wav" for role in roster["roles"]}|{"manifest.json"}
    with zipfile.ZipFile(io.BytesIO(artifact)) as z:
        members=z.infolist()
        if len(members)!=len(names) or {m.filename for m in members}!=names or any(m.compress_type!=zipfile.ZIP_STORED or m.flag_bits&1 or m.file_size!=m.compress_size or m.file_size>LIMIT for m in members):
            raise ValueError("wrong ZIP member roster")
        if z.read("manifest.json")!=manifest(plan):raise ValueError("wrong manifest")
        for role in roster["roles"]:
            if mono(z.read(role+".wav"),roster["rate"],roster["frames"])!=roster["role_sha256"][role]:
                raise ValueError("wrong stem for "+role)
    return {"accepted":True,"roles":roster["roles"],"frames":roster["frames"]}

def produce(source_path, approval_path, pin, out, ffmpeg):
    out=Path(out);source=read(source_path);approval=read(approval_path,65536)
    plan=contract(source,approval,pin);roster=plan["roster"]
    if out.exists() or out.is_symlink():raise FileExistsError(out)
    with tempfile.TemporaryDirectory(dir=out.parent) as directory:
        p=Path(directory);src=p/"source.wav";src.write_bytes(source)
        candidate=p/"stems.zip"
        with zipfile.ZipFile(candidate,"w",compression=zipfile.ZIP_STORED) as z:
            z.writestr("manifest.json",manifest(plan))
            for i,role in enumerate(roster["roles"]):
                stem=p/(role+".wav")
                subprocess.run([ffmpeg,"-nostdin","-v","error","-i",str(src),"-af",f"pan=mono|c0=c{i}","-c:a","pcm_s16le",str(stem)],check=True,timeout=30)
                z.writestr(stem.name,read(stem))
        report=verify(read(candidate,LIMIT+1024*1024),plan)
        if read(source_path)!=source or read(approval_path,65536)!=approval:raise ValueError("inputs changed")
        os.link(candidate,out)
        return report

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode",choices=["produce","verify"]);p.add_argument("source");p.add_argument("approval");p.add_argument("artifact")
    p.add_argument("--approval-sha256",required=True);p.add_argument("--ffmpeg",default="ffmpeg");a=p.parse_args()
    try:
        if a.mode=="produce":r=produce(a.source,a.approval,a.approval_sha256,a.artifact,a.ffmpeg)
        else:
            src=read(a.source);app=read(a.approval,65536);raw=read(a.artifact,LIMIT+1024*1024)
            r=verify(raw,contract(src,app,a.approval_sha256))
            if read(a.source)!=src or read(a.approval,65536)!=app or read(a.artifact,LIMIT+1024*1024)!=raw:raise ValueError("inputs changed")
        print(json.dumps(r));return 0
    except (OSError,ValueError,TypeError,RuntimeError,struct.error,zipfile.BadZipFile,wave.Error,subprocess.SubprocessError) as e:
        print(json.dumps({"accepted":False,"error":str(e)}));return 2
if __name__=="__main__":raise SystemExit(main())
