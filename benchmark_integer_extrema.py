"""Benchmark exact extrema without audio files, dependencies, or approximate arithmetic."""
import argparse
from fractions import Fraction
import hashlib
import json
from random import Random
from statistics import median
from time import perf_counter
import onset

def fraction_audit(samples,width,lo,hi,threshold):
    values=onset.powers(samples,width,lo,hi)
    low=high=next(values)
    for row in values:
        if row[1]<low[1]:low=row
        if row[1]>high[1]:high=row
    return dict(min_power=low[1],max_power=high[1],min_start=low[0],max_start=high[0],
        starts=hi-lo+1,threshold=threshold,classification=('all_at_or_above' if low[1]>=threshold else
        'all_below' if high[1]<threshold else 'alignment_sensitive'))

def fraction_shared(a,b,width,lo,hi,blo,bhi):
    rows=((y[1]-x[1],x[0],y[0]) for x,y in zip(onset.powers(a,width,lo,hi),onset.powers(b,width,blo,bhi),strict=True))
    low=high=next(rows)
    for row in rows:
        if row[0]<low[0]:low=row
        if row[0]>high[0]:high=row
    return dict(model='shared_offset',min_b_minus_a=low[0],max_b_minus_a=high[0],
        min_starts=list(low[1:]),max_starts=list(high[1:]))

def run(n,repeats):
    if not 1024<=n<=1_000_000 or not 1<=repeats<=5:raise ValueError('bounded benchmark size')
    rng=Random(1550)
    a=[rng.randint(-32768,32767) for _ in range(n)]
    b=[rng.randint(-32768,32767) for _ in range(n)]
    width=256;hi=n-width-1;threshold=Fraction(1,3)
    cases=[('audit',lambda:fraction_audit(a,width,0,hi,threshold),lambda:onset.audit(a,width,0,hi,threshold)),
        ('shared',lambda:fraction_shared(a,b,width,0,hi,1,hi+1),lambda:onset.compare(a,b,width,0,hi,1,hi+1,'shared_offset'))]
    result={}
    for label,baseline,candidate in cases:
        times=[[],[]];baseline_result=baseline()
        for i in range(repeats):
            for j in ([0,1] if i%2==0 else [1,0]):
                start=perf_counter();output=(baseline,candidate)[j]();times[j].append(perf_counter()-start)
                assert output==baseline_result
        digest=hashlib.sha256(json.dumps(baseline_result,sort_keys=True,default=str).encode()).hexdigest()
        result[label]={'starts':hi+1,'repeats':repeats,'fraction_stream_seconds':median(times[0]),
            'integer_extrema_seconds':median(times[1]),'report_sha256':digest}
    return result

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--frames',type=int,default=300000);p.add_argument('--repeats',type=int,default=3)
    args=p.parse_args();print(json.dumps(run(args.frames,args.repeats),indent=2,sort_keys=True))
