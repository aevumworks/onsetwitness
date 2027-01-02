"""Conservative selected-answer ordering across explicitly bounded clocks."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

LIMIT=1024*1024
MAX=10**18

def interval(value):
    if not isinstance(value,list) or len(value)!=2 or any(type(n) is not int or abs(n)>MAX for n in value) or value[0]>value[1]:
        raise ValueError("ordered bounded integer nanosecond interval required")
    return tuple(value)

def offset_window(trips,drift):
    # Each bound constrains worker-minus-client offset at the final event,
    # after widening for the independently approved max offset change.
    if type(drift) is not int or not 0<=drift<=MAX:
        raise ValueError("explicit nonnegative offset-change bound required")
    if not isinstance(trips,list) or not 1<=len(trips)<=1024:
        raise ValueError("explicit bounded calibration roster")
    lows=[];highs=[]
    for trip in trips:
        if not isinstance(trip,dict) or set(trip)!={"a","b","c","d"}:
            raise ValueError("four-timestamp calibration required")
        a,b,c,d=(interval(trip[k]) for k in ("a","b","c","d"))
        if a[0]>d[1] or b[0]>c[1]:
            raise ValueError("contradictory within-clock ordering")
        low=c[0]-d[1]-drift
        high=b[1]-a[0]+drift
        if low>high:
            raise ValueError("incompatible roundtrip bounds")
        lows.append(low);highs.append(high)
    result=(max(lows),min(highs))
    if result[0]>result[1]:
        raise ValueError("inconsistent offset bounds")
    return result

def review(plan,trace):
    if not isinstance(plan,dict) or set(plan)!={"response_id","owner","answer_id","receiver_clock","final_clock","max_offset_change_ns"}:
        raise ValueError("approved identity and clock plan required")
    for key in ("response_id","owner","answer_id","receiver_clock","final_clock"):
        if type(plan[key]) is not str or not plan[key] or len(plan[key])>128:
            raise ValueError("explicit identity or clock required")
    if not isinstance(trace,dict) or set(trace)!={"final","markers","calibrations"}:
        raise ValueError("trace shape")
    final=trace["final"]
    if not isinstance(final,dict) or set(final)!={"response_id","clock","kind","ns"} or final["clock"]!=plan["final_clock"] or final["response_id"]!=plan["response_id"]:
        raise ValueError("final event clock mismatch")
    if final["kind"] not in ("client-observed-final","server-final"):
        raise ValueError("explicit final observation kind required")
    f=interval(final["ns"])
    drift=plan["max_offset_change_ns"]
    same=plan["receiver_clock"]==plan["final_clock"]
    if type(drift) is not int or not 0<=drift<=MAX:
        raise ValueError("invalid drift bound")
    if same:
        if trace["calibrations"]!=[] or drift!=0:
            raise ValueError("same-clock trace requires no offset calibration")
        offset=(0,0)
    else:
        if final["kind"]!="server-final":
            raise ValueError("cross-clock final must explicitly be server final")
        offset=offset_window(trace["calibrations"],drift)
    # If worker = client + offset, each possible final in the worker's
    # clock maps into this conservative interval in receiver time.
    projected=(f[0]-offset[1],f[1]-offset[0])
    markers=trace["markers"]
    if not isinstance(markers,list) or len(markers)>1024:
        raise ValueError("bounded marker list required")
    selected=[]
    for row in markers:
        if not isinstance(row,dict) or set(row)!={"response_id","owner","answer_id","kind","clock","ns"} or row["clock"]!=plan["receiver_clock"] or row["response_id"]!=plan["response_id"]:
            raise ValueError("marker clock or shape")
        if not isinstance(row["owner"],str) or not isinstance(row["answer_id"],str) or row["kind"] not in ("answer","progress"):
            raise ValueError("marker identity or kind")
        bounds=interval(row["ns"])
        if row["owner"]==plan["owner"] and row["answer_id"]==plan["answer_id"] and row["kind"]=="answer":
            selected.append(bounds)
    if not selected:
        raise ValueError("no selected substantive receiver marker")
    # Bounds for earliest recorded selected marker; no claim of unobserved events.
    first=(min(row[0] for row in selected),min(row[1] for row in selected))
    verdict="early" if first[1]<projected[0] else "at-or-after" if first[0]>=projected[1] else "inconclusive"
    return {"verdict":verdict,"final_kind":final["kind"],"offset_ns":list(offset),"final_receiver_ns":list(projected),"earliest_recorded_selected_ns":list(first),"selected_markers":len(selected)}

def unique(pairs):
    result={}
    for key,value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key]=value
    return result

def read(path):
    with path.open("rb") as stream:
        data=stream.read(LIMIT+1)
    if len(data)>LIMIT:raise ValueError("input budget")
    return data

def main(args=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("plan",type=Path);p.add_argument("trace",type=Path)
    p.add_argument("--plan-sha256",required=True)
    a=p.parse_args(args)
    try:
        raw=read(a.plan)
        if hashlib.sha256(raw).hexdigest()!=a.plan_sha256:raise ValueError("plan pin")
        report=review(json.loads(raw,object_pairs_hook=unique),json.loads(read(a.trace),object_pairs_hook=unique))
        print(json.dumps(report));return {"early":0,"at-or-after":1,"inconclusive":2}[report["verdict"]]
    except (OSError,ValueError,TypeError,RecursionError) as exc:
        print(json.dumps({"unavailable":str(exc)}));return 2
if __name__=="__main__":sys.exit(main())
