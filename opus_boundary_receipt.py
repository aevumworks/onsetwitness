"""Compare native decoded Ogg Opus boundaries independently of packet payloads."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess

MAX_BYTES = 16 * 1024 * 1024
MAX_SAMPLES = 60 * 48000
HEX = re.compile(r"SHA256:[0-9a-f]{64}", re.I)

def crc_table():
    table = []
    for i in range(256):
        c = i << 24
        for _ in range(8):
            c = ((c << 1) ^ (0x04c11db7 if c & 0x80000000 else 0)) & 0xffffffff
        table.append(c)
    return table

CRC = crc_table()

def ogg_crc(data):
    c = 0
    for byte in data:
        c = ((c << 8) & 0xffffffff) ^ CRC[(c >> 24) ^ byte]
    return c

def pages(data):
    pos = 0
    output = []
    serial = None
    previous_gp = 0
    while pos < len(data):
        if len(data)-pos < 27 or data[pos:pos+5] != b"OggS\0":
            raise ValueError("invalid Ogg page")
        count = data[pos+26]
        if len(data)-pos < 27+count:
            raise ValueError("truncated Ogg lacing")
        size = 27+count+sum(data[pos+27:pos+27+count])
        if pos+size > len(data):
            raise ValueError("truncated Ogg payload")
        page = bytearray(data[pos:pos+size])
        expected = struct.unpack_from("<I", page, 22)[0]
        page[22:26] = b"\0"*4
        if ogg_crc(page) != expected:
            raise ValueError("Ogg page CRC mismatch")
        struct.pack_into("<I", page, 22, expected)
        gp, identity, seq = struct.unpack_from("<QII", page, 6)
        if serial is None:
            serial = identity
        if identity != serial or seq != len(output) or page[5] & ~7:
            raise ValueError("only sequential single logical stream supported")
        if bool(page[5] & 2) != (not output) or (output and output[-1][5] & 4):
            raise ValueError("unexpected stream boundary")
        if gp != (1<<64)-1:
            if gp < previous_gp:
                raise ValueError("nonmonotonic granule position")
            previous_gp = gp
        output.append(page)
        if len(output)>10000:
            raise ValueError("Ogg page limit")
        pos += size
    if not output or not output[-1][5]&4:
        raise ValueError("missing final Ogg page")
    return output

def header(data):
    pp = pages(data)
    first = pp[0]; j = 27+first[26]
    if first[26]!=1 or first[27]!=19 or first[j:j+9]!=b"OpusHead\x01":
        raise ValueError("only single-packet OpusHead version 1 supported")
    channels = first[j+9]
    if channels not in (1,2) or first[j+18]!=0:
        raise ValueError("only mapping family zero mono/stereo supported")
    skip = struct.unpack_from("<H",first,j+10)[0]
    granule = struct.unpack_from("<Q",pp[-1],6)[0]
    span = granule-skip
    if not 0<span<=MAX_SAMPLES:
        raise ValueError("unsupported declared sample count")
    return {"channels":channels,"pre_skip":skip,"final_granule":granule,"declared_samples":span}

def command(tool,*args):
    return subprocess.run([tool,*map(str,args)],check=True,capture_output=True,timeout=30).stdout

def observe(path):
    if not path.is_file() or not 0<path.stat().st_size<=MAX_BYTES:
        raise ValueError("expected trusted local Ogg file, at most 16 MiB")
    path = path.resolve(strict=True)
    with path.open("rb") as file:
        data = file.read(MAX_BYTES+1)
    if len(data)>MAX_BYTES:
        raise ValueError("input byte limit")
    declared = header(data)
    probe = json.loads(command("ffprobe","-v","error","-f","ogg","-show_streams","-show_packets",
                               "-show_data_hash","sha256","-show_entries",
                               "stream=codec_name,codec_type,sample_rate,channels:packet=data_hash","-of","json",path))
    streams = probe["streams"]
    if len(streams)!=1 or streams[0].get("codec_name")!="opus" or streams[0].get("sample_rate")!="48000" or streams[0].get("channels")!=declared["channels"]:
        raise ValueError("native stream disagrees with supported Opus header")
    packets = [item["data_hash"] for item in probe["packets"]]
    if not 0<len(packets)<=24000 or any(not isinstance(h,str) or not HEX.fullmatch(h) for h in packets):
        raise ValueError("packet evidence unavailable")
    pcm = command("ffmpeg","-v","error","-nostdin","-xerror","-f","ogg","-c:a","opus","-i",path,
                  "-map","0:a:0","-t","61","-c:a","pcm_s16le","-f","s16le","-")
    frame = 2*declared["channels"]
    if len(pcm)%frame or len(pcm)//frame!=declared["declared_samples"]:
        raise ValueError("native decoded sample count disagrees with declaration")
    with path.open("rb") as file:
        if file.read(MAX_BYTES+1)!=data:
            raise ValueError("source changed during review")
    return {**declared,"decoded_samples":len(pcm)//frame,"pcm_sha256":hashlib.sha256(pcm).hexdigest(),
            "packet_count":len(packets)}, packets, pcm

def compare(reference, delivery):
    a, ap, _ = observe(reference)
    b, bp, _ = observe(delivery)
    boundaries = all(a[k]==b[k] for k in ("channels","pre_skip","final_granule","declared_samples"))
    return {"scope":"single_ogg_opus_native_s16le_and_boundary_declarations",
            "matches":boundaries and ap==bp and a["pcm_sha256"]==b["pcm_sha256"],
            "boundary_declarations_match":boundaries,"packet_payloads_match":ap==bp,
            "decoded_pcm_matches":a["pcm_sha256"]==b["pcm_sha256"] and a["channels"]==b["channels"],
            "reference":a,"delivery":b}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("reference",type=Path);p.add_argument("delivery",type=Path)
    args=p.parse_args()
    try:
        result=compare(args.reference,args.delivery)
    except (OSError,ValueError,KeyError,TypeError,subprocess.SubprocessError) as exc:
        p.exit(2,"review unavailable ("+type(exc).__name__+")\n")
    print(json.dumps(result,indent=2))
    return int(not result["matches"])

if __name__=="__main__":
    raise SystemExit(main())
