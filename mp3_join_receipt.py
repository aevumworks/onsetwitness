"""Verify ordered MP3 segment delivery with packet and native decoded PCM receipts."""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import subprocess

MAX_BYTES=16*1024*1024
MAX_SECONDS=60
RATES={8000,11025,12000,16000,22050,24000,32000,44100,48000}
HEX=re.compile(r"SHA256:[0-9a-f]{64}",re.I)


def unique(pairs):
    result={}
    for k,v in pairs:
        if k in result:raise ValueError("duplicate JSON key")
        result[k]=v
    return result


def read_bounded(path):
    if not path.is_file():raise ValueError("ordinary local file required")
    with path.open("rb") as f:
        data=f.read(MAX_BYTES+1)
    if not 0<len(data)<=MAX_BYTES:raise ValueError("file byte budget")
    return data


def validate_plan(contract):
    if (type(contract) is not dict or set(contract)!={"schema","segments"}
            or contract["schema"]!="onsetwitness.mp3-join.v1"):
        raise ValueError("contract")
    rows=contract["segments"]
    if type(rows) is not list or not 1<=len(rows)<=64:raise ValueError("ordered source roster")
    for row in rows:
        if type(row) is not dict or set(row)!={"path","sha256"}:raise ValueError("segment")
        p=row["path"];digest=row["sha256"]
        if type(p) is not str or not 1<=len(p)<=4096 or "\\" in p or ":" in p or any(x in ("",".","..") for x in p.split("/")):
            raise ValueError("relative POSIX path required")
        if type(digest) is not str or not re.fullmatch("[0-9a-f]{64}",digest):raise ValueError("source digest")
    return rows


def command(tool,*args):
    r=subprocess.run([tool,*map(str,args)],check=True,capture_output=True,timeout=30)
    if r.stderr:raise ValueError("native decode/probe reported error")
    return r.stdout


def observe(path,expected_sha=None):
    raw=read_bounded(path)
    if expected_sha is not None and hashlib.sha256(raw).hexdigest()!=expected_sha:
        raise ValueError("source digest mismatch")
    probe=json.loads(command("ffprobe","-v","error","-protocol_whitelist","file,pipe",
                             "-f","mp3","-show_streams","-show_packets","-show_data_hash","sha256",
                             "-show_entries","stream=codec_name,codec_type,sample_rate,channels:packet=data_hash",
                             "-of","json",path))
    streams=probe.get("streams",[])
    if len(streams)!=1:raise ValueError("one MP3 stream required")
    stream=streams[0]
    rate=stream.get("sample_rate");channels=stream.get("channels")
    if (stream.get("codec_name")!="mp3" or stream.get("codec_type")!="audio" or
            type(rate) is not str or not rate.isdecimal() or int(rate) not in RATES or
            type(channels) is not int or channels not in (1,2)):
        raise ValueError("native mono/stereo MP3 required")
    rate=int(rate)
    packets=[x.get("data_hash","") for x in probe.get("packets",[])]
    if not 1<=len(packets)<=10000 or any(not isinstance(x,str) or not HEX.fullmatch(x) for x in packets):
        raise ValueError("packet evidence unavailable")
    pcm=command("ffmpeg","-v","error","-nostdin","-xerror","-protocol_whitelist","file,pipe",
                "-f","mp3","-i",path,"-map","0:a:0","-t",str(MAX_SECONDS+1),
                "-c:a","pcm_s16le","-f","s16le","-")
    frame=channels*2
    if len(pcm)%frame or not 1<=len(pcm)//frame<=MAX_SECONDS*rate:
        raise ValueError("decoded frame budget")
    if read_bounded(path)!=raw:raise ValueError("source changed")
    return rate,channels,packets,pcm


def decode_roster(root,contract):
    rows=validate_plan(contract);root=Path(root).resolve(strict=True)
    if not root.is_dir():raise ValueError("ordinary source root required")
    rate=channels=None;packets=[];counts=[];parts=[];total_bytes=0
    for row in rows:
        path=(root/PurePosixPath(row["path"])).resolve(strict=True)
        if not path.is_relative_to(root):raise ValueError("source outside approved root")
        total_bytes+=path.stat().st_size
        if total_bytes>MAX_BYTES:raise ValueError("aggregate source budget")
        r,c,p,pcm=observe(path,row["sha256"])
        if rate is None:rate,channels=r,c
        if (r,c)!=(rate,channels):raise ValueError("inconsistent approved sample formats")
        counts.append(len(pcm)//(2*c));parts.append(pcm);packets.extend(p)
        if sum(counts)>MAX_SECONDS*rate or len(packets)>10000:raise ValueError("aggregate output budget")
    return rate,channels,packets,counts,b"".join(parts)


def compare(root,contract,delivered):
    rate,channels,packets,counts,expected=decode_roster(root,contract)
    r,c,p,pcm=observe(Path(delivered).resolve(strict=True))
    if (r,c)!=(rate,channels):raise ValueError("delivery sample format differs or unsupported")
    actual=len(pcm)//(2*channels);planned=sum(counts)
    match_packets=p==packets;match_pcm=hashlib.sha256(pcm).hexdigest()==hashlib.sha256(expected).hexdigest()
    return {"scope":"ordered_approved_mp3_native_packet_and_s16le_timeline",
            "matched":match_packets and match_pcm and actual==planned,
            "sample_rate":rate,"channels":channels,"approved_segment_frames":counts,
            "expected_frames":planned,"delivered_frames":actual,"frame_delta":actual-planned,
            "packet_payloads_match":match_packets,"decoded_pcm_matches":match_pcm}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path);p.add_argument("contract",type=Path);p.add_argument("delivery",type=Path)
    p.add_argument("--require-contract-sha256",required=True);a=p.parse_args()
    try:
        raw=read_bounded(a.contract)
        if hashlib.sha256(raw).hexdigest()!=a.require_contract_sha256:raise ValueError("contract pin")
        r=compare(a.root,json.loads(raw,object_pairs_hook=unique),a.delivery)
    except (ValueError,OSError,TypeError,KeyError,subprocess.SubprocessError,RecursionError):
        p.exit(2,"MP3 join evidence unavailable\n")
    print(json.dumps(r,sort_keys=True));return int(not r["matched"])


if __name__=="__main__":raise SystemExit(main())
