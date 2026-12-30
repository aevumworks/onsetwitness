"""Measure observed nonfinite ranges before and after native float resampling.

Local CPython 3.12 comparison with 360cd13: one million float samples,
two channels, complete receipts equal, median of three scans. Float32
finite 95.1 to 25.2 ms; sparse 97.7 to 54.8 ms; dense 221.4 to 216.5 ms.
Float64 finite 83.3 to 22.5 ms; sparse 95.5 to 38.2 ms; dense 215.8 to
216.4 ms. This measures range classification, not FFmpeg's resampling.
"""
import argparse
from array import array
import sys
import json
import math
from pathlib import Path
import struct
import subprocess
from float_wave_receipt import read_float_wave

MAX_RAW=16*1024*1024
MAX_RUNS=256


def nonfinite_ranges(raw,bits,channels):
    if bits not in (32,64) or channels not in (1,2):
        raise ValueError("unsupported sample representation")
    width=bits//8
    if len(raw)% (channels*width) or not len(raw)<=MAX_RAW:
        raise ValueError("invalid float frame extent")
    out=[{"channel_zero_based":i,"nonfinite_samples":0,"run_count":0,"runs":[]} for i in range(channels)]
    last=[None]*channels
    # A complete finite block cannot change any nonfinite range. Use a
    # bounded native array scan first; only exceptional blocks need the
    # per-sample coordinate path. Blocks align with both channel layouts.
    fmt="<f" if bits==32 else "<d"
    code="f" if bits==32 else "d"
    view=memoryview(raw)
    block_bytes=65536
    for start in range(0,len(raw),block_bytes):
        block=view[start:start+block_bytes]
        values=array(code)
        if values.itemsize==width:
            values.frombytes(block)
            if sys.byteorder!="little":values.byteswap()
            if all(map(math.isfinite,values)):
                continue
        for i,(value,) in enumerate(struct.iter_unpack(fmt,block),start//width):
            if math.isfinite(value):continue
            channel=i%channels;frame=i//channels
            row=out[channel];row["nonfinite_samples"]+=1
            if last[channel] is None or frame!=last[channel]+1:
                row["run_count"]+=1
                if len(row["runs"])<MAX_RUNS:row["runs"].append([frame,frame+1])
            elif row["run_count"]<=MAX_RUNS:
                row["runs"][-1][1]=frame+1
            last[channel]=frame
    for x in out:x["ranges_truncated"]=x["run_count"]>len(x["runs"])
    return {"frames":len(raw)//(channels*width),"nonfinite_samples":sum(x["nonfinite_samples"] for x in out),
            "channels":out}


def native_resample(data,bits,channels,source_rate,target_rate):
    if bits not in (32,64) or channels not in (1,2) or any(type(r)is not int or not 8000<=r<=192000 for r in (source_rate,target_rate)):
        raise ValueError("unsupported rate/layout")
    align=channels*(bits//8)
    if not len(data) or len(data)%align or len(data)>MAX_RAW:
        raise ValueError("invalid source payload budget")
    frames=len(data)//align
    projected=(frames*target_rate+source_rate-1)//source_rate
    if (projected+4096)*align>MAX_RAW:
        raise ValueError("projected output budget exceeded")
    fmt="f32le" if bits==32 else "f64le"
    proc=subprocess.run(["ffmpeg","-v","error","-nostdin","-f",fmt,"-ar",str(source_rate),
                         "-ac",str(channels),"-i","pipe:0","-ar",str(target_rate),"-ac",str(channels),
                         "-f",fmt,"pipe:1"],input=bytes(data),capture_output=True,check=True,timeout=30)
    out=proc.stdout
    if not out or len(out)>MAX_RAW or len(out)%align or len(out)//align>projected+4096:
        raise ValueError("unsupported native output extent")
    return out


def review(raw,target_rate):
    bits,channels,rate,data=read_float_wave(raw)
    source=nonfinite_ranges(data,bits,channels)
    converted=native_resample(data,bits,channels,rate,target_rate)
    output=nonfinite_ranges(converted,bits,channels)
    return {"source_rate":rate,"target_rate":target_rate,"bits":bits,"source":source,
            "output":output,"matched":source["nonfinite_samples"]==output["nonfinite_samples"]==0}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("wav",type=Path);p.add_argument("--target-rate",required=True,type=int)
    a=p.parse_args()
    try:
        if not a.wav.is_file():raise ValueError("expected local WAV")
        with a.wav.open("rb") as f:raw=f.read(MAX_RAW+1)
        if len(raw)>MAX_RAW:raise ValueError("source byte budget")
        r=review(raw,a.target_rate)
    except (OSError,ValueError,subprocess.SubprocessError,struct.error):
        p.exit(2,"native float resample evidence unavailable\n")
    print(json.dumps(r,sort_keys=True))
    return int(not r["matched"])


if __name__=="__main__":raise SystemExit(main())
