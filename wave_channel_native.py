"""Actual native FFmpeg role remaps with invented PCM diagnostic markers."""
import hashlib
import itertools
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
from wave_channel_roster import review,decode

LAYOUTS=[("quad","quad(side)",["FL","FR","BL","BR"]),
         ("5.1","5.1(side)",["FL","FR","FC","LFE","BL","BR"]),
         ("7.1","7.1(wide)",["FL","FR","FC","LFE","BL","BR","SL","SR"])]
def replay(ffmpeg="ffmpeg"):
    version=subprocess.check_output([ffmpeg,"-version"],text=True).splitlines()[0].split()[2]
    rows=[]
    with tempfile.TemporaryDirectory() as folder:
        p=Path(folder)
        for (layout,other,roles),frames in itertools.product(LAYOUTS,(31,128)):
            n=len(roles);data=p/"source.pcm"
            # Invented diagnostic integers, not music or existing recordings.
            raw=b"".join(struct.pack("<h",1000*(i+1)+t) for t in range(frames) for i in range(n))
            data.write_bytes(raw)
            want=dict(rate=48000,frames=frames,roles=roles,role_sha256={r:hashlib.sha256(b"".join(struct.pack("<h",1000*(i+1)+t) for t in range(frames))).hexdigest() for i,r in enumerate(roles)})
            base=p/"baseline.wav";alias=p/"relabeled.wav";swapped=p/"swapped.wav"
            for fmt,out in ((layout,base),(other,alias)):
                subprocess.run([ffmpeg,"-v","error","-y","-f","s16le","-ar","48000","-ac",str(n),"-channel_layout",fmt,"-i",str(data),"-c:a","pcm_s16le",str(out)],check=True,timeout=10)
            pan=layout+"|"+"|".join(f"c{i}=c{1-i if i<2 else i}" for i in range(n))
            subprocess.run([ffmpeg,"-v","error","-y","-i",str(base),"-af","pan="+pan,"-c:a","pcm_s16le",str(swapped)],check=True,timeout=10)
            for name,path in (("correct",base),("relabeled",alias),("swapped",swapped)):
                r=review(path.read_bytes(),want);obs,samples=decode(path.read_bytes())
                same_unordered=sorted(obs["role_sha256"].values())==sorted(want["role_sha256"].values())
                assert same_unordered and r["accepted"]==(name=="correct")
                rows.append(dict(layout=layout,frames=frames,case=name,same_pcm_bytes=samples==raw,same_unordered_channel_hashes=same_unordered,receipt=r))
    return dict(ffmpeg=version,cases=rows)
if __name__=="__main__":print(json.dumps(replay(*sys.argv[1:]),indent=2))
