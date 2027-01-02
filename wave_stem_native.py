"""Exercise native role-bound export with invented diagnostic markers."""
import json
import io
import struct
import subprocess
import sys
import tempfile
from pathlib import Path
import zipfile
from wave_channel_native import LAYOUTS
from wave_stem_pack import digest,produce,verify

def replay(ffmpeg):
    results=[]
    with tempfile.TemporaryDirectory() as d:
        p=Path(d)
        for layout,_,roles in LAYOUTS:
            for frames in (31,128):
                raw=p/"src.pcm";src=p/"src.wav";ap=p/"approved.json";out=p/"stems.zip"
                raw.write_bytes(b"".join(struct.pack("<h",1000*(i+1)+t) for t in range(frames) for i in range(len(roles))))
                subprocess.run([ffmpeg,"-v","error","-y","-f","s16le","-ar","48000","-ac",str(len(roles)),"-channel_layout",layout,"-i",str(raw),"-c:a","pcm_s16le",str(src)],check=True)
                plan={"source_sha256":digest(src.read_bytes()),"roster":dict(rate=48000,frames=frames,roles=roles,role_sha256={role:digest(b"".join(struct.pack("<h",1000*(i+1)+t) for t in range(frames))) for i,role in enumerate(roles)})}
                ap.write_text(json.dumps(plan));pin=digest(ap.read_bytes())
                assert produce(src,ap,pin,out,ffmpeg)["accepted"]
                original=out.read_bytes()
                try:produce(src,ap,pin,out,ffmpeg)
                except FileExistsError:pass
                else:raise AssertionError("overwrite")
                assert out.read_bytes()==original
                with zipfile.ZipFile(out) as z:members={n:z.read(n) for n in z.namelist()}
                for case in ("swap","omit"):
                    bad=members.copy()
                    if case=="swap":bad["FL.wav"],bad["FR.wav"]=bad["FR.wav"],bad["FL.wav"]
                    else:del bad["FR.wav"]
                    buffer=io.BytesIO()
                    with zipfile.ZipFile(buffer,"w") as z:
                        for n,v in bad.items():z.writestr(n,v)
                    try:verify(buffer.getvalue(),plan)
                    except ValueError:pass
                    else:raise AssertionError(case)
                results.append(dict(layout=layout,frames=frames,stems=len(roles),exact=True,swap_rejected=True,omission_rejected=True,overwrite_refused=True))
                out.unlink()
    return results
if __name__=="__main__":print(json.dumps(replay(sys.argv[1]),indent=2))
