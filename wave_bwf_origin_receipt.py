"""Compare explicit Broadcast Wave first-sample origin and PCM16 content."""
import argparse,hashlib,json,re,struct
from pathlib import Path
from wave_cue_receipt import chunks,MAX_BYTES
from onset import PCM_GUID

def read(path):
    with Path(path).open("rb") as f:raw=f.read(MAX_BYTES+1)
    if len(raw)>MAX_BYTES:raise ValueError("WAV byte budget")
    return raw

def inspect(raw):
    if (not 12<=len(raw)<=MAX_BYTES or raw[:4]!=b"RIFF" or raw[8:12]!=b"WAVE"
        or int.from_bytes(raw[4:8],"little")+8!=len(raw)):
        raise ValueError("complete bounded RIFF/WAVE required")
    selected={}
    for index,(kind,blob) in enumerate(chunks(raw[12:])):
        if index>=10000 or kind==b'LIST' and blob[:4]==b'wavl':raise ValueError('unsupported chunk inventory')
        if kind in (b"fmt ",b"data",b"bext"):
            if kind in selected:raise ValueError("duplicate selected chunk")
            selected[kind]=blob
    fmt=selected.get(b"fmt ",b"")
    if len(fmt) not in (16,40):raise ValueError("integer PCM only")
    tag,channels,rate,byte_rate,align,bits=struct.unpack_from("<HHIIHH",fmt)
    if tag==65534 and len(fmt)==40:
        extra,valid,mask,guid=struct.unpack_from("<HHI16s",fmt,16)
        if extra!=22 or valid!=16 or guid!=PCM_GUID:raise ValueError("exact extensible PCM16 required")
    elif tag!=1 or len(fmt)!=16:raise ValueError("integer PCM only")
    data=selected.get(b"data")
    if channels not in (1,2) or not rate or bits!=16 or align!=channels*2 or byte_rate!=rate*align or not data or len(data)%align:
        raise ValueError("complete mono/stereo PCM16 required")
    origin=None
    if b"bext" in selected:
        b=selected[b"bext"]
        if len(b)<602 or struct.unpack_from("<H",b,346)[0] not in (0,1,2):
            raise ValueError("unsupported BEXT declaration")
        origin=int.from_bytes(b[338:346],"little")
    return {"sample_rate":rate,"channels":channels,"frames":len(data)//align,
            "pcm_sha256":hashlib.sha256(data).hexdigest(),"time_reference_samples":origin}

def compare(approved,delivered,pin):
    if not isinstance(pin,str) or not re.fullmatch("[0-9a-f]{64}",pin) or hashlib.sha256(approved).hexdigest()!=pin:
        raise ValueError("approved source digest mismatch")
    a,b=inspect(approved),inspect(delivered)
    if a["time_reference_samples"] is None:raise ValueError("approved explicit BEXT required")
    pcm=all(a[k]==b[k] for k in ("sample_rate","channels","frames","pcm_sha256"))
    origin=a["sample_rate"]==b["sample_rate"] and a["time_reference_samples"]==b["time_reference_samples"]
    return {"matches":pcm and origin,"same_pcm":pcm,"same_origin":origin,
            "approved":a,"delivered":b,"scope":"literal_bext_origin_and_same_rate_pcm16","calendar_time_checked":False}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("approved",type=Path);p.add_argument("delivered",type=Path);p.add_argument("--require-approved-sha256",required=True);a=p.parse_args()
    try:r=compare(read(a.approved),read(a.delivered),a.require_approved_sha256)
    except (OSError,ValueError,struct.error):p.exit(2,"BWF origin evidence unavailable\n")
    print(json.dumps(r,sort_keys=True));return int(not r["matches"])
if __name__=="__main__":raise SystemExit(main())
