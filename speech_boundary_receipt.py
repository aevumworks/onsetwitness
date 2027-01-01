"""Check streamed text releases against explicitly approved sentence ends."""
import argparse,json
from pathlib import Path

def projection(s):
    return "".join(c for c in s if not c.isspace())

def review(text,ends,chunks,emissions,min_chars=20):
    if not isinstance(text,str) or len(text)>100000 or not isinstance(ends,list) or any(type(x) is not int or not 0<x<=len(text) for x in ends) or ends!=sorted(set(ends)):
        raise ValueError("ordered explicit sentence end offsets required")
    if type(min_chars) is not int or not 1<=min_chars<=10000:raise ValueError("invalid minimum")
    if not isinstance(chunks,list) or not isinstance(emissions,list) or len(chunks)!=len(emissions) or not 1<=len(chunks)<=10000 or any(not isinstance(x,str) for x in chunks+emissions) or "".join(chunks)!=text:
        raise ValueError("chunk roster must reconstruct source")
    expected=[]; actual=[]; bad=[]; heard=""; received=0; end=0
    source=projection(text)
    for i,(chunk,emit) in enumerate(zip(chunks,emissions),1):
        received+=len(chunk)
        # Do not credit a final mark until a later non-whitespace character
        # confirms that more text has arrived. Explicit offsets are the oracle.
        eligible=[v for v in ends if end<v<received and projection(text[v:received])]
        if eligible:
            candidate=eligible[-1]
            if len(" ".join(text[end:candidate].split()))>=min_chars:end=candidate
        expected.append(len(projection(text[:end])))
        heard+=projection(emit)
        actual.append(len(heard))
        if not source.startswith(heard) or len(heard)!=expected[-1]:bad.append(i)
    return {"matches":not bad,"mismatch_steps":bad,"expected_released":expected,"observed_released":actual,
            "observed_prefix_preserved":source.startswith(heard),
            "expected_first":next((i for i,v in enumerate(expected,1) if v),None),
            "observed_first":next((i for i,v in enumerate(actual,1) if v),None)}
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("input",type=Path);a=p.parse_args()
    try:
        data=json.loads(a.input.read_text(encoding="utf8"))
        if not isinstance(data,dict):raise ValueError("object required")
        r=review(**data);print(json.dumps(r,indent=2));return int(not r["matches"])
    except (OSError,ValueError,TypeError,KeyError) as e:print(json.dumps({"error":str(e)}));return 2
if __name__=="__main__":raise SystemExit(main())
