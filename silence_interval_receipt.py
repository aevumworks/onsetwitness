"""Half-open silence interval acceptance for an independently retained sample clock."""
from collections import Counter
from fractions import Fraction

def zero_runs(samples, minimum):
    """Reference for synthetic zero/nonzero PCM16, not general voice detection."""
    if type(minimum) is not int or minimum <= 0:
        raise ValueError("positive minimum frames required")
    start=None;out=[]
    for i,x in enumerate(samples):
        if type(x) is not int or not -32768<=x<=32767 or 0<abs(x)<1000:
            raise ValueError("calibration requires exact zero or magnitude >= 1000")
        if x==0:
            if start is None:start=i
        elif start is not None:
            if i-start>=minimum:out.append((start,i))
            start=None
    if start is not None and i+1-start>=minimum:out.append((start,i+1))
    return out

def frame_from_seconds(value, rate):
    if type(rate) is not int or rate<=0 or type(value) is not str or len(value)>32:
        raise ValueError("exact decimal time and positive integer rate required")
    frames=Fraction(value)*rate
    if frames.denominator!=1 or frames<0:
        raise ValueError("timestamp not on approved sample clock")
    return int(frames)

def review(expected, starts, ends, frames):
    if type(frames) is not int or frames<0:
        raise ValueError("invalid frame extent")
    prev=0
    for row in expected:
        if len(row)!=2 or any(type(v) is not int for v in row) or not prev<=row[0]<row[1]<=frames:
            raise ValueError("invalid approved interval")
        prev=row[1]
    def compare(approved, observed):
        if any(type(v) is not int or not 0<=v<=frames for v in observed):
            raise ValueError("invalid observed sample boundary")
        a,b=Counter(approved),Counter(observed)
        return {"missing":sum((a-b).values()),"unexpected":sum((b-a).values()),
                "ordered_match":list(approved)==list(observed)}
    def compare_ordered(endpoint, observed):
        # Approved intervals are strictly ordered; each endpoint is unique.
        # Count multiset overlap by merging ordered observations without
        # allocating two counters or endpoint lists. Unordered input retains
        # the general Counter semantics (including duplicate observations).
        if type(expected) not in (list,tuple) or type(observed) not in (list,tuple):
            return compare([row[endpoint] for row in expected],observed)
        index=matched=0
        previous=-1
        for value in observed:
            if type(value) is not int or not 0<=value<=frames:
                raise ValueError("invalid observed sample boundary")
            if value<previous:
                return compare([row[endpoint] for row in expected],observed)
            previous=value
            while index<len(expected) and expected[index][endpoint]<value:
                index+=1
            if index<len(expected) and expected[index][endpoint]==value:
                matched+=1
                index+=1
        return {"missing":len(expected)-matched,
                "unexpected":len(observed)-matched,
                "ordered_match":len(expected)==len(observed)==matched}
    left=compare_ordered(0,starts)
    right=compare_ordered(1,ends)
    return {"matched":left["ordered_match"] and right["ordered_match"],"starts":left,"ends":right}
