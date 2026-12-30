"""Compare continuous vs independently restarted PCM16 resampling."""
import argparse
from bisect import bisect_left
from fractions import Fraction
import json
from pathlib import Path
import struct
import subprocess
import wave

MAX_SAMPLES = 2_000_000
MAX_CHUNKS = 64


def resample(raw, source_rate, target_rate):
    result = subprocess.run(["ffmpeg","-v","error","-f","s16le","-ar",str(source_rate),
        "-ac","1","-i","pipe:0","-ar",str(target_rate),"-ac","1","-f","s16le","pipe:1"],
        input=raw,capture_output=True,check=True,timeout=30)
    if len(result.stdout)%2 or not result.stdout:
        raise ValueError("missing or malformed PCM output")
    return result.stdout


def _difference_statistics(whole, joined, cut_rows):
    """Exact ordinal comparison; ignore byte-identical fixed-size blocks."""
    if len(whole)!=len(joined):
        return None,None,None
    difference_count=max_abs_delta=0
    aligned_cuts=bool(cut_rows) and all(row["cut_delta_samples"]=="0" for row in cut_rows)
    cuts=[row["observed_join_cut"] for row in cut_rows]
    outside_seams=0 if aligned_cuts else None
    for offset in range(0,len(whole),8192):
        a,b=whole[offset:offset+8192],joined[offset:offset+8192]
        if a==b:
            continue
        pairs=zip(struct.iter_unpack("<h",a),struct.iter_unpack("<h",b))
        for index,(a,b) in enumerate(pairs,offset//2):
            delta=abs(a[0]-b[0])
            if not delta:continue
            difference_count+=1
            max_abs_delta=max(max_abs_delta,delta)
            if aligned_cuts:
                k=bisect_left(cuts,index)
                neighbours=cuts[max(0,k-1):k+1]
                outside_seams+=int(min(abs(index-n) for n in neighbours)>64)
    return difference_count,max_abs_delta,outside_seams


def compare(raw, source_rate, target_rate, chunk_samples):
    if (type(source_rate) is not int or type(target_rate) is not int
        or not 8000 <= source_rate <= 192000 or not 8000 <= target_rate <= 192000
        or type(chunk_samples) is not int or chunk_samples <= 0
        or not raw or len(raw)%2):
        raise ValueError("expected nonempty PCM16 and bounded integer rates/chunk size")
    count=len(raw)//2
    nchunks=(count+chunk_samples-1)//chunk_samples
    if (count>MAX_SAMPLES or nchunks>MAX_CHUNKS
        or Fraction(count*target_rate,source_rate)>MAX_SAMPLES):
        raise ValueError("sample or chunk budget exceeded")
    whole=resample(raw,source_rate,target_rate)
    parts=[]; cut_rows=[]; cumulative=0
    for offset in range(0,count,chunk_samples):
        fragment=raw[offset*2:(offset+chunk_samples)*2]
        piece=resample(fragment,source_rate,target_rate)
        parts.append(piece)
        cumulative+=len(piece)//2
        end=offset+len(fragment)//2
        if end<count:
            ideal=Fraction(end*target_rate,source_rate)
            cut_rows.append({"source_cut_sample":end,"ideal_output_cut":str(ideal),
                             "observed_join_cut":cumulative,
                             "cut_delta_samples":str(cumulative-ideal)})
    joined=b"".join(parts)
    difference_count,max_abs_delta,outside_seams=_difference_statistics(whole,joined,cut_rows)
    return {"source_rate":source_rate,"target_rate":target_rate,
            "source_samples":count,"chunk_count":nchunks,
            "whole_samples":len(whole)//2,"joined_samples":len(joined)//2,
            "length_delta_samples":(len(joined)-len(whole))//2,
            "cuts":cut_rows,"different_ordinal_samples_if_equal_length":difference_count,
            "max_abs_pcm16_delta_if_equal_length":max_abs_delta,
            "different_samples_outside_64_of_aligned_cuts":outside_seams,
            "pcm_exact":whole==joined}


def read_mono(path):
    with wave.open(str(path),"rb") as stream:
        if (stream.getnchannels()!=1 or stream.getsampwidth()!=2
            or stream.getcomptype()!="NONE" or stream.getnframes()>MAX_SAMPLES):
            raise ValueError("expected bounded uncompressed mono PCM16 WAV")
        n=stream.getnframes()
        raw=stream.readframes(n)
        if len(raw)!=n*2:
            raise ValueError("truncated WAV")
        return raw,stream.getframerate()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("wav",type=Path)
    p.add_argument("--chunk-samples",type=int,required=True)
    p.add_argument("--to-rate",type=int,default=48000)
    args=p.parse_args()
    try:
        raw,rate=read_mono(args.wav)
        r=compare(raw,rate,args.to_rate,args.chunk_samples)
    except (ValueError,OSError,wave.Error,EOFError,subprocess.SubprocessError) as exc:
        p.exit(2,f"Cannot compare resampling: {exc}\n")
    print(json.dumps(r,indent=2))
    return int(not r["pcm_exact"])


if __name__=="__main__":
    raise SystemExit(main())
