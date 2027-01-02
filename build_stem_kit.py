"""Build a local, invented PCM stem-delivery trial (FFmpeg required)."""
import io
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import zipfile

from wave_channel_roster import PCM_GUID
from wave_stem_pack import digest,produce

def pack(entries):
    buffer=io.BytesIO()
    with zipfile.ZipFile(buffer,"w") as z:
        for name,data in sorted(entries.items()):
            info=zipfile.ZipInfo(name,(2020,1,1,0,0,0))
            info.create_system=3;info.external_attr=0o100644<<16
            z.writestr(info,data)
    return buffer.getvalue()

def build(ffmpeg):
    roles=["FL","FR","FC","LFE","BL","BR"];frames=128;rate=48000;n=len(roles)
    # Independent intended sample numbers and conventional 5.1 mask.
    samples={r:b"".join(struct.pack("<h",1000*(i+1)+t) for t in range(frames)) for i,r in enumerate(roles)}
    pcm=b"".join(samples[r][t*2:t*2+2] for t in range(frames) for r in roles)
    fmt=struct.pack("<HHIIHHHHI16s",65534,n,rate,rate*n*2,n*2,16,22,16,63,PCM_GUID)
    body=b"WAVEfmt "+struct.pack("<I",len(fmt))+fmt+b"data"+struct.pack("<I",len(pcm))+pcm
    source=b"RIFF"+struct.pack("<I",len(body))+body
    approval=json.dumps({"source_sha256":digest(source),"roster":{"rate":rate,"frames":frames,"roles":roles,"role_sha256":{r:digest(v) for r,v in samples.items()}}},indent=2).encode()+b"\n"
    pin=digest(approval)
    with tempfile.TemporaryDirectory() as folder:
        p=Path(folder);src=p/"source.wav";ap=p/"approval.json";out=p/"correct.zip"
        src.write_bytes(source);ap.write_bytes(approval)
        produce(src,ap,pin,out,ffmpeg)
        with zipfile.ZipFile(out) as z:entries={name:z.read(name) for name in z.namelist()}
    correct=pack(entries)
    bad=entries.copy();bad["FL.wav"],bad["FR.wav"]=bad["FR.wav"],bad["FL.wav"]
    missing=entries.copy();del missing["LFE.wav"]
    relabeled=entries.copy();relabeled["manifest.json"]=entries["manifest.json"]+b"\n"
    root=Path(__file__).resolve().parent
    readme=f"""# Exact 5.1 to mono stem delivery exercise

No installation or audio playback required. Python 3.10+.
These are invented diagnostic samples, not recordings or music.

From this extracted directory, run each command:

    python -B wave_stem_pack.py verify source.wav approval.json correct.zip --approval-sha256 {pin}
    python -B wave_stem_pack.py verify source.wav approval.json swapped.zip --approval-sha256 {pin}
    python -B wave_stem_pack.py verify source.wav approval.json omitted.zip --approval-sha256 {pin}
    python -B wave_stem_pack.py verify source.wav approval.json changed-manifest.zip --approval-sha256 {pin}

Only correct.zip passes; the other three must return 2.
The source, approval and its pinned digest represent the independent intended inputs.
The wrong channel pair has exactly the same set of WAV bytes but exchanged filenames.
Playback, mixing quality, and optional metadata are out of scope.
To regenerate a correct candidate (FFmpeg required), replace verify with produce
and correct.zip with new.zip in the first command.
"""
    return pack({"README.md":readme.encode(),"source.wav":source,"approval.json":approval,
                 "correct.zip":correct,"swapped.zip":pack(bad),"omitted.zip":pack(missing),
                 "changed-manifest.zip":pack(relabeled),**{name:(root/name).read_bytes() for name in ("wave_stem_pack.py","wave_channel_roster.py")}})
if __name__=="__main__":
    with open(sys.argv[2],"xb") as f:f.write(build(sys.argv[1]))
