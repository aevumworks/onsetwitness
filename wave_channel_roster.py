"""Check exact declared WAVE extensible PCM16 role-to-samples delivery."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct

PCM_GUID=bytes.fromhex("0100000000001000800000aa00389b71")
ROLES=("FL","FR","FC","LFE","BL","BR","FLC","FRC","BC","SL","SR","TC","TFL","TFC","TFR","TBL","TBC","TBR")
LIMIT=32*1024*1024

def read(path,cap=LIMIT):
    path=Path(path)
    if path.is_symlink() or not path.is_file():raise ValueError("regular local file required")
    with path.open("rb") as f:raw=f.read(cap+1)
    if len(raw)>cap:raise ValueError("file budget")
    return raw

def decode(raw):
    if len(raw)>LIMIT or len(raw)<12 or raw[:4]!=b"RIFF" or raw[8:12]!=b"WAVE" or struct.unpack_from("<I",raw,4)[0]+8!=len(raw):
        raise ValueError("bounded RIFF/WAVE required")
    pos=12;fmt=None;data=None;chunks=0
    while pos<len(raw):
        chunks+=1
        if chunks>10000 or len(raw)-pos<8:raise ValueError("invalid chunk inventory")
        tag,size=struct.unpack_from("<4sI",raw,pos);start=pos+8;pos=start+size+(size%2)
        if pos>len(raw):raise ValueError("truncated chunk")
        if tag==b"fmt ":
            if fmt is not None or size!=40:raise ValueError("unique extensible format required")
            fmt=raw[start:start+size]
        if tag==b"data":
            if data is not None or fmt is None:raise ValueError("unique ordered data required")
            data=raw[start:start+size]
    if fmt is None or not data:raise ValueError("missing PCM data")
    tag,n,rate,byte_rate,align,bits,extra,valid,mask,guid=struct.unpack("<HHIIHHHHI16s",fmt)
    if tag!=65534 or not 2<=n<=18 or not 0<rate<=768000 or align!=n*2 or byte_rate!=rate*align or bits!=16 or extra!=22 or valid!=16 or guid!=PCM_GUID or not mask or mask>>len(ROLES) or mask.bit_count()!=n or len(data)%align:
        raise ValueError("explicit PCM16 speaker mask required")
    roles=[role for i,role in enumerate(ROLES) if mask&(1<<i)]
    frames=len(data)//align
    hashes={}
    for i,role in enumerate(roles):
        channel=bytearray(frames*2)
        channel[0::2]=data[2*i::align];channel[1::2]=data[2*i+1::align]
        hashes[role]=hashlib.sha256(channel).hexdigest()
    return dict(rate=rate,frames=frames,roles=roles,role_sha256=hashes),data

def review(raw,expected):
    observed,_=decode(raw)
    if type(expected) is not dict or set(expected)!={"rate","frames","roles","role_sha256"} or type(expected["rate"]) is not int or type(expected["frames"]) is not int or type(expected["roles"]) is not list or any(type(x) is not str or x not in ROLES for x in expected["roles"]) or len(expected["roles"])!=len(set(expected["roles"])) or type(expected["role_sha256"]) is not dict or set(expected["role_sha256"])!=set(expected["roles"]) or any(type(v) is not str or not re.fullmatch("[0-9a-f]{64}",v) for v in expected["role_sha256"].values()):
        raise ValueError("explicit approved role digest roster required")
    changed=[r for r in expected["roles"] if r in observed["role_sha256"] and expected["role_sha256"][r]!=observed["role_sha256"][r]]
    return dict(accepted=observed==expected,observed=observed,
                missing=[r for r in expected["roles"] if r not in observed["roles"]],
                extra=[r for r in observed["roles"] if r not in expected["roles"]],changed=changed)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("artifact");p.add_argument("approval");p.add_argument("--approval-sha256",required=True)
    a=p.parse_args()
    def unique(items):
        d={}
        for k,v in items:
            if k in d:raise ValueError("duplicate JSON key")
            d[k]=v
        return d
    try:
        approval=read(a.approval,65536)
        if hashlib.sha256(approval).hexdigest()!=a.approval_sha256:raise ValueError("approval pin")
        raw=read(a.artifact);r=review(raw,json.loads(approval,object_pairs_hook=unique))
        if read(a.artifact)!=raw or read(a.approval,65536)!=approval:raise ValueError("file changed")
        print(json.dumps(r));return 0 if r["accepted"] else 1
    except (OSError,ValueError,TypeError,struct.error) as e:
        print(json.dumps({"accepted":False,"error":str(e)}));return 2
if __name__=="__main__":raise SystemExit(main())
