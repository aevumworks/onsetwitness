"""Review equal-weight mono-sum cancellation in a trusted stereo PCM16 WAV."""
import argparse
from fractions import Fraction
import json
from pathlib import Path
import struct
import wave

MAX_FRAMES=1_000_000


def assess(raw,block_frames,minimum):
    if (len(raw)%4 or not 0<len(raw)//4<=MAX_FRAMES
            or type(block_frames) is not int or not 1<=block_frames<=MAX_FRAMES
            or not 0<=minimum<=1):raise ValueError("invalid sample budget, block, or threshold")
    n=len(raw)//4
    total_l=total_r=total_mix=0
    low=silent=blocks=0;first_low=None;worst=None
    # The CLI uses exact rational thresholds. Keep the same comparison
    # for other numeric callers while avoiding one Fraction per block.
    threshold=(minimum.numerator,minimum.denominator) if type(minimum) is Fraction else None
    # For ordinary diagnostic blocks, test exact zero bytes before
    # decoding samples. This skips genuinely silent blocks in C while
    # preserving one report entry per original block. Small blocks keep
    # the single streaming pass to avoid excessive slice overhead.
    if block_frames>=128 and type(raw) is bytes:
        def block_sums():
            width=block_frames*4
            view=memoryview(raw)
            for start in range(0,len(raw),width):
                end=min(len(raw),start+width)
                if raw.count(b"\0",start,end)==end-start:
                    yield 0,0,0
                    continue
                lsum=rsum=mix=0
                for l,r in struct.iter_unpack("<hh",view[start:end]):
                    lsum+=l*l;rsum+=r*r;mix+=(l+r)**2
                yield lsum,rsum,mix
    else:
        def block_sums():
            lsum=rsum=mix=0
            for i,(l,r) in enumerate(struct.iter_unpack("<hh",raw),1):
                lsum+=l*l;rsum+=r*r;mix+=(l+r)**2
                if i%block_frames==0 or i==n:
                    yield lsum,rsum,mix
                    lsum=rsum=mix=0
    for block_l,block_r,block_mix in block_sums():
        total_l+=block_l;total_r+=block_r;total_mix+=block_mix
        if block_l+block_r==0:silent+=1
        else:
            numerator, denominator = block_mix, 2*(block_l+block_r)
            if worst is None or numerator*worst[1] < worst[0]*denominator:
                worst = (numerator,denominator)
            below = (numerator*threshold[1] < threshold[0]*denominator
                     if threshold is not None else Fraction(numerator,denominator)<minimum)
            if below:
                low+=1
                if first_low is None:first_low=blocks*block_frames
        blocks+=1
    ratio=Fraction(total_mix,2*(total_l+total_r)) if total_l+total_r else None
    return {"frames":n,"block_frames":block_frames,"blocks":blocks,
            "left_sample_square_sum":total_l,"right_sample_square_sum":total_r,
            "mean_channel_power_ratio_retained":str(ratio) if ratio is not None else None,
            "minimum_non_silent_block_ratio":str(Fraction(*worst)) if worst is not None else None,
            "minimum_declared_ratio":str(minimum),"blocks_below":low,
            "silent_blocks":silent,"first_below_start_frame":first_low}


def inspect(path,block_frames,minimum):
    path=Path(path)
    if not path.is_file() or path.stat().st_size>4*MAX_FRAMES+65536:
        raise ValueError("need small trusted local WAV")
    with wave.open(str(path),"rb") as f:
        n=f.getnframes()
        if f.getnchannels()!=2 or f.getsampwidth()!=2 or f.getcomptype()!="NONE" or not 0<n<=MAX_FRAMES:
            raise ValueError("need two-channel uncompressed PCM16")
        raw=f.readframes(n)
        if len(raw)!=4*n:raise ValueError("truncated WAV")
        return {"sample_rate":f.getframerate(),**assess(raw,block_frames,minimum)}


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("wav",type=Path);p.add_argument("--block-frames",type=int,required=True)
    p.add_argument("--minimum-retained",required=True,help="ratio 0..1, e.g. 1/4")
    a=p.parse_args(argv)
    try:
        if len(a.minimum_retained)>32:raise ValueError("threshold too long")
        r=inspect(a.wav,a.block_frames,Fraction(a.minimum_retained))
    except (ValueError,OSError,wave.Error,EOFError,ZeroDivisionError) as exc:
        p.exit(2,f"Review unavailable: {type(exc).__name__}\n")
    print(json.dumps(r,indent=2))
    return int(r["blocks_below"]>0)


if __name__=="__main__":raise SystemExit(main())
