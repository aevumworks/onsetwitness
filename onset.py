"""Audit score-aligned PCM energy under explicit sample-position uncertainty."""
import argparse
from fractions import Fraction
import json
from math import log10
import os
from pathlib import Path
import struct
import wave

FULL_SCALE_SQUARED=32768**2
MAX_FRAMES=8_000_000
PCM_GUID=bytes.fromhex("0100000000001000800000aa00389b71")

def check_riff(stream):
    """Require an unambiguous bounded PCM16 chunk layout before decoding."""
    header = stream.read(12)
    if len(header) != 12 or header[:4] != b"RIFF" or header[8:] != b"WAVE":
        raise ValueError("expected little-endian RIFF/WAVE")
    end = 8 + struct.unpack_from("<I", header, 4)[0]
    if end != os.fstat(stream.fileno()).st_size:
        raise ValueError("RIFF declared extent differs from file length")
    seen = set()
    count = 0
    data_frames = None
    while stream.tell() < end:
        count += 1
        if count > 10000 or end - stream.tell() < 8:
            raise ValueError("invalid or excessive RIFF chunk inventory")
        kind, size = struct.unpack("<4sI", stream.read(8))
        start = stream.tell()
        next_chunk = start + size + (size % 2)
        if next_chunk > end:
            raise ValueError("truncated RIFF chunk")
        if kind in (b"fmt ", b"data"):
            if kind in seen:
                raise ValueError("duplicate RIFF fmt or data chunk")
            seen.add(kind)
            if kind == b"fmt ":
                if size < 16:
                    raise ValueError("truncated RIFF format chunk")
                tag, channels, rate, byte_rate, align, bits = struct.unpack("<HHIIHH", stream.read(16))
                if channels != 1 or bits != 16 or align != 2 or rate <= 0 or byte_rate != rate * align:
                    raise ValueError("inconsistent mono PCM16 format declaration")
                if tag == 65534:
                    if size != 40:
                        raise ValueError("unsupported extensible PCM16 format size")
                    extra,valid,_mask,guid=struct.unpack("<HHI16s",stream.read(24))
                    if extra != 22 or valid != 16 or guid != PCM_GUID:
                        raise ValueError("expected exactly 16 valid bits in the extensible PCM16 format")
                elif tag != 1:
                    raise ValueError("expected integer PCM WAV format")

            elif b"fmt " not in seen or size % 2 or not 0 < size <= 2 * MAX_FRAMES:
                raise ValueError("invalid or unsupported PCM16 data chunk extent")
            else:
                data_frames = size // 2
        stream.seek(next_chunk)
    if seen != {b"fmt ", b"data"}:
        raise ValueError("expected exactly one fmt and one data chunk")
    stream.seek(0)
    return data_frames


def read_wav(path):
    """Read one unambiguous little-endian, mono, PCM16 RIFF WAV."""
    try:
        with open(path, "rb") as source:
            check_riff(source)
            with wave.open(source, "rb") as f:
                if f.getnchannels()!=1 or f.getsampwidth()!=2 or f.getcomptype()!="NONE":
                    raise ValueError("expected mono, uncompressed 16-bit PCM WAV")
                frames,rate=f.getnframes(),f.getframerate()
                if not 0<frames<=MAX_FRAMES or rate<=0:
                    raise ValueError("unsupported WAV duration or sample rate")
                raw=f.readframes(frames+1)
                if len(raw)!=2*frames:
                    raise ValueError("truncated or inconsistent PCM data")
    except (wave.Error,EOFError,struct.error) as e:
        raise ValueError("invalid or unsupported WAV") from e
    return rate, [i for (i,) in struct.iter_unpack("<h",raw)]

def _squared_sums(samples,window,start_min,start_max):
    """Yield exact integer window energies with one common denominator."""
    if (any(type(n) is not int for n in (window,start_min,start_max))
        or window<=0 or start_min<0 or start_max<start_min
        or start_max+window>len(samples) or len(samples)>MAX_FRAMES):
        raise ValueError("all starts must support the entire nonempty window")
    if any(type(x) is not int or not -32768<=x<32768 for x in samples):
        raise ValueError("samples must be signed PCM16 integers")
    total=sum(x*x for x in samples[start_min:start_min+window])
    yield start_min,total
    for i in range(start_min+1,start_max+1):
        total+=samples[i+window-1]**2-samples[i-1]**2
        yield i,total

def powers(samples,window,start_min,start_max):
    """Yield (integer start, exact normalized mean square) in start order."""
    values=_squared_sums(samples,window,start_min,start_max)
    start,total=next(values)
    denom=window*FULL_SCALE_SQUARED
    yield start,Fraction(total,denom)
    for start,total in values:
        yield start,Fraction(total,denom)

def audit(samples,window,start_min,start_max,threshold):
    if type(threshold) not in (str,Fraction,int):
        raise ValueError("power threshold must be an exact rational")
    threshold=Fraction(threshold)
    if not 0<=threshold<=1:
        raise ValueError("normalized power threshold must be 0..1")
    values=_squared_sums(samples,window,start_min,start_max)
    min_start,min_total=next(values)
    max_start,max_total=min_start,min_total
    for start,value in values:
        if value<min_total:
            min_start,min_total=start,value
        if value>max_total:
            max_start,max_total=start,value
    denom=window*FULL_SCALE_SQUARED
    min_power,max_power=Fraction(min_total,denom),Fraction(max_total,denom)
    classification=("all_at_or_above" if min_power>=threshold else
                    "all_below" if max_power<threshold else "alignment_sensitive")
    return dict(min_power=min_power,max_power=max_power,min_start=min_start,max_start=max_start,
                starts=start_max-start_min+1,threshold=threshold,classification=classification)

def compare(a,b,window,a_min,a_max,b_min,b_max,model):
    """Power(B) minus Power(A); explicitly declare how alignment can vary."""
    if model=="shared_offset":
        if a_max-a_min!=b_max-b_min:
            raise ValueError("shared offset requires the same number of sample positions")
        differences=((fetch_b[1]-fetch_a[1],fetch_a[0],fetch_b[0])
                     for fetch_a,fetch_b in zip(_squared_sums(a,window,a_min,a_max),
                                                    _squared_sums(b,window,b_min,b_max),strict=True))
        low=high=next(differences)
        for value in differences:
            if value[0]<low[0]: low=value
            if value[0]>high[0]: high=value
        denom=window*FULL_SCALE_SQUARED
        low=(Fraction(low[0],denom),*low[1:])
        high=(Fraction(high[0],denom),*high[1:])
    elif model=="independent_offsets":
        left,right=audit(a,window,a_min,a_max,0),audit(b,window,b_min,b_max,0)
        low=(right["min_power"]-left["max_power"],left["max_start"],right["min_start"])
        high=(right["max_power"]-left["min_power"],left["min_start"],right["max_start"])
    else:
        raise ValueError("unknown alignment model")
    return dict(model=model,min_b_minus_a=low[0],max_b_minus_a=high[0],
                min_starts=[low[1],low[2]],max_starts=[high[1],high[2]])

def audit_wav(path,window,start_min,start_max,threshold):
    """Audit only the selected sample extent, retaining absolute witnesses."""
    if (any(type(n) is not int for n in (window,start_min,start_max)) or
            window<=0 or start_min<0 or start_max<start_min):
        raise ValueError("all starts must support the entire nonempty window")
    try:
        with open(path,"rb") as source:
            before=os.fstat(source.fileno())
            declared=check_riff(source)
            with wave.open(source,"rb") as f:
                if f.getnchannels()!=1 or f.getsampwidth()!=2 or f.getcomptype()!="NONE":
                    raise ValueError("expected mono, uncompressed 16-bit PCM WAV")
                frames,rate=f.getnframes(),f.getframerate()
                if not 0<frames<=MAX_FRAMES or rate<=0 or frames!=declared:
                    raise ValueError("unsupported WAV duration, rate or data extent")
                if start_max+window>frames:
                    raise ValueError("all starts must support the entire nonempty window")
                count=start_max-start_min+window
                f.setpos(start_min)
                raw=f.readframes(count)
                if len(raw)!=2*count:
                    raise ValueError("truncated or inconsistent PCM data")
            after=os.fstat(source.fileno())
            if (before.st_size,before.st_mtime_ns,before.st_ctime_ns)!=(after.st_size,after.st_mtime_ns,after.st_ctime_ns):
                raise ValueError("WAV changed during audit")
    except (wave.Error,EOFError,struct.error) as e:
        raise ValueError("invalid or unsupported WAV") from e
    samples=[i for (i,) in struct.iter_unpack("<h",raw)]
    result=audit(samples,window,0,start_max-start_min,threshold)
    result["min_start"]+=start_min
    result["max_start"]+=start_min
    return rate,result


def dbfs(power):
    """Finite display approximation; zero power has no finite dBFS."""
    return None if power==0 else round(10*log10(float(power)),6)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("wav",type=Path)
    p.add_argument("--window-samples",type=int,required=True)
    p.add_argument("--start-min",type=int,required=True)
    p.add_argument("--start-max",type=int,required=True)
    p.add_argument("--threshold-power",required=True)
    args=p.parse_args()
    try:
        rate,result=audit_wav(args.wav,args.window_samples,args.start_min,args.start_max,args.threshold_power)
    except (OSError,ValueError,ZeroDivisionError) as e:
        p.error(str(e))
    result.update(sample_rate=rate,window_samples=args.window_samples,
                  min_dbfs=dbfs(result["min_power"]),max_dbfs=dbfs(result["max_power"]))
    print(json.dumps(result,default=str,sort_keys=True,indent=2))

if __name__=="__main__":
    main()
