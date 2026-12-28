"""Compare explicit Opus gain declarations separately from decoded sample evidence."""
import argparse
import json
from pathlib import Path
import re
import struct
import subprocess
import tempfile
from opus_boundary_receipt import MAX_BYTES, compare, header, pages

FIELDS=("R128_TRACK_GAIN","R128_ALBUM_GAIN")


def tag_gains(packet):
    if not packet.startswith(b"OpusTags"):
        raise ValueError("expected OpusTags")
    pos=8
    def uint():
        nonlocal pos
        if pos+4>len(packet):raise ValueError("truncated comment length")
        n=struct.unpack_from("<I",packet,pos)[0];pos+=4
        return n
    def field():
        nonlocal pos
        n=uint()
        if n>65536 or pos+n>len(packet):raise ValueError("comment field budget")
        raw=packet[pos:pos+n];pos+=n
        return raw
    field() # vendor is not part of the chosen policy
    count=uint()
    if count>256:raise ValueError("comment count budget")
    gains={}
    for _ in range(count):
        raw=field()
        key,sep,value=raw.partition(b"=")
        name=key.decode("ascii").upper()
        if not sep:raise ValueError("invalid comment")
        if name not in FIELDS:continue
        if name in gains or not re.fullmatch(rb"[+-]?[0-9]{1,5}",value):
            raise ValueError("ambiguous gain declaration")
        num=int(value)
        if not -32768<=num<=32767:raise ValueError("gain range")
        gains[name]=num
    if any(packet[pos:]):raise ValueError("unsupported comment packet trailer")
    return {name:gains.get(name) for name in FIELDS}


def declarations(raw):
    header(raw) # enforce existing bounded stream/OpusHead contract
    pp=pages(raw)
    first=pp[0];start=27+first[26]
    output=struct.unpack_from("<h",first,start+16)[0]
    if len(pp)<3:raise ValueError("missing tag/audio page")
    second=pp[1];lace=second[27:27+second[26]]
    # Explicit scope: complete standalone comment packet on the second page.
    if second[5]!=0 or not lace or lace[-1]==255 or any(x!=255 for x in lace[:-1]):
        raise ValueError("unsupported OpusTags page layout")
    return {"output_gain_q78":output,**tag_gains(bytes(second[27+second[26]:]))}


def snapshot(source,dest):
    with source.open("rb") as handle:raw=handle.read(MAX_BYTES+1)
    if not 0<len(raw)<=MAX_BYTES:raise ValueError("bounded source required")
    result=declarations(raw);dest.write_bytes(raw)
    return result


def review(reference,delivery):
    with tempfile.TemporaryDirectory() as td:
        a=Path(td)/"reference.ogg";b=Path(td)/"delivery.ogg"
        x,y=snapshot(reference,a),snapshot(delivery,b)
        native=compare(a,b)
    return {"matched":x==y and native["matches"],"same_gain_declarations":x==y,
            "reference_gain":x,"delivery_gain":y,"native_pcm_and_boundary":native["matches"],
            "packet_payloads_match":native["packet_payloads_match"],"decoded_pcm_matches":native["decoded_pcm_matches"]}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("reference",type=Path);p.add_argument("delivery",type=Path);a=p.parse_args()
    try:r=review(a.reference,a.delivery)
    except (OSError,ValueError,KeyError,TypeError,struct.error,subprocess.SubprocessError):
        p.exit(2,"Opus gain evidence unavailable\n")
    print(json.dumps(r,sort_keys=True));return int(not r["matched"])


if __name__=="__main__":raise SystemExit(main())
