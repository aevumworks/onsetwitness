"""Replay one licensed external recording without shipping the audio."""
from hashlib import sha256
import io
import json
from pathlib import Path
import sys
import wave
from onset import audit,dbfs

SOURCE_SHA256="13c6173490b9eb89acc9892ae3b920495744045369a33ecc7f2ccb3b5581aa99"

def report(path):
    with Path(path).open("rb") as f:
        data=f.read(100001)
    if sha256(data).hexdigest()!=SOURCE_SHA256:
        raise ValueError("expected original hash-pinned VSCO2 WAV")
    with wave.open(io.BytesIO(data),"rb") as w:
        if (w.getnchannels(),w.getsampwidth(),w.getframerate(),w.getnframes())!=(2,3,44100,12451):
            raise ValueError("unexpected PCM source format")
        pcm=w.readframes(w.getnframes())
    # Explicit left-channel truncation; no mix, resampling or dither.
    samples=[int.from_bytes(pcm[i:i+3],"little",signed=True)>>8 for i in range(0,len(pcm),6)]
    result={}
    for t in ("1/1000","1/1250"):
        out=audit(samples,882,221,661,t)
        out.update(min_dbfs=dbfs(out["min_power"]),max_dbfs=dbfs(out["max_power"]))
        result[t]=out
    assert result["1/1000"]["classification"]=="all_below"
    assert result["1/1250"]["classification"]=="alignment_sensitive"
    return dict(source_sha256=SOURCE_SHA256,sample_rate=44100,frames=len(samples),
                interpretation="file-relative origin, not annotated onset",
                nominal_start=441,start_min=221,start_max=661,window=882,thresholds=result)

if __name__=="__main__":
    if len(sys.argv)!=2:
        raise SystemExit("Usage: replay_viola.py original.wav")
    print(json.dumps(report(sys.argv[1]),default=str,sort_keys=True,indent=2))
