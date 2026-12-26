"""Measure FFmpeg loudnorm input statistics under an explicit mono playback assumption."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import struct
import subprocess
import wave

MAX_FRAMES=1_000_000


def measure(raw,rate,channels,mono_as):
    if (channels not in (1,2) or mono_as not in ("single","dual")
            or type(rate) is not int or not 8000<=rate<=48000
            or len(raw)%(2*channels) or not rate<=len(raw)//(2*channels)<=MAX_FRAMES):
        raise ValueError("expected 1s or longer bounded PCM16 mono/stereo at 8–48kHz")
    playback="stereo" if channels==2 else mono_as
    mode="true" if channels==1 and mono_as=="dual" else "false"
    # Only validated, local raw samples; the normalized output goes to null.
    cmd=["ffmpeg","-hide_banner","-nostats","-nostdin","-protocol_whitelist","pipe",
         "-f","s16le","-ar",str(rate),"-ac",str(channels),
         "-channel_layout","mono" if channels==1 else "stereo","-i","pipe:0",
         "-af",f"loudnorm=I=-23:LRA=7:TP=-2:dual_mono={mode}:print_format=json",
         "-f","null","-"]
    proc=subprocess.run(cmd,input=raw,capture_output=True,timeout=45,check=True)
    blocks=re.findall(rb'\{\s*"input_i"\s*:[^{}]*\}',proc.stderr)
    if len(blocks)!=1:raise ValueError("expected exactly one loudnorm input report")
    data=json.loads(blocks[0])
    values={k:float(data[k]) for k in ("input_i","input_tp","input_lra","input_thresh")}
    if not all(math.isfinite(x) for x in values.values()):
        raise ValueError("finite gated input loudness unavailable")
    peak=max(abs(x[0]) for x in struct.iter_unpack("<h",raw))
    return {"sample_rate":rate,"channels":channels,"frames":len(raw)//(2*channels),
            "playback_projection":playback,"sample_peak":peak,
            "pcm_sha256":hashlib.sha256(raw).hexdigest(),
            "integrated_lufs":values["input_i"],"filter_reported_peak_dbtp":values["input_tp"],
            "loudness_range_lu":values["input_lra"],"relative_threshold_lufs":values["input_thresh"]}


def inspect(path,mono_as):
    path=Path(path)
    if not path.is_file() or path.stat().st_size>4*MAX_FRAMES+65536:
        raise ValueError("expected small trusted PCM16 WAV")
    with wave.open(str(path),"rb") as stream:
        n=stream.getnframes();c=stream.getnchannels();rate=stream.getframerate()
        if stream.getsampwidth()!=2 or stream.getcomptype()!="NONE" or c not in (1,2) or not 1<=n<=MAX_FRAMES:
            raise ValueError("unsupported WAV")
        raw=stream.readframes(n)
        if len(raw)!=n*c*2:raise ValueError("truncated WAV")
    return measure(raw,rate,c,mono_as)


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("wav",type=Path)
    p.add_argument("--mono-as",choices=("single","dual"),required=True)
    a=p.parse_args(argv)
    try:r=inspect(a.wav,a.mono_as)
    except (OSError,ValueError,KeyError,wave.Error,EOFError,subprocess.SubprocessError) as exc:
        p.exit(2,f"review unavailable: {type(exc).__name__}\n")
    print(json.dumps(r,indent=2))
    return 0


if __name__=="__main__":raise SystemExit(main())
