"""NumPy-only convolution geometry replay of a pinned reported mask expression."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import numpy as np
from causal_mask_receipt import expected,review,sha

PIN="73ce27a5da6cd727ca683dbff528651b7a2dc6e27133628f6da885f6c0cc1e4a"
def raw(x):return json.dumps(x,sort_keys=True,separators=(",",":")).encode()
def propagated(valid,padded,stages):
    mask=np.arange(padded,dtype=np.int64)<valid;result=[]
    for s in stages:
        k,step=s["kernel"],s["stride"]
        conv=np.convolve(np.pad(mask.astype(np.int64),(k-1,0)),np.ones(k,dtype=np.int64),mode="valid")[::step]>0
        brute=[any(mask[j] for j in range(max(0,i*step-k+1),i*step+1)) for i in range(len(conv))]
        assert conv.tolist()==brute
        mask=conv;result.append("".join("1" if z else "0" for z in mask))
    return result

def replay(path):
    source=path.read_bytes()
    assert sha(source)==PIN
    text=source.decode()
    start=text.index("class MoonshineStreamingCausalConv1d")
    body=text[start:text.index("class MoonshineStreamingLayerNorm",start)]
    assert "mask = nn.functional.conv1d(mask.float(), weight, stride=self.stride)" in body
    assert "mask = mask > 0" in body and "self.left_pad = (kernel_size - 1) * dilation" in body
    stages=[{"kernel":5,"stride":2},{"kernel":5,"stride":2}]
    lengths=(0,1,4,5,399,400,401,2200)
    plan={"padded_frames":2200,"stages":stages,"samples":[{"id":f"s{i}","input_frames":n} for i,n in enumerate(lengths)]}
    approved=raw(plan);pin=sha(approved);targets=expected(plan)
    before={"samples":[{"id":f"s{i}","stage_masks":propagated(n,2200,stages)} for i,n in enumerate(lengths)]}
    after={"samples":[{"id":key,"stage_masks":["1"*v+"0"*(p-v) for p,v in masks]} for key,masks in targets.items()]}
    rows=[]
    with TemporaryDirectory() as d:
        a=Path(d)/"plan";b=Path(d)/"mask";a.write_bytes(approved)
        for label,candidate,code in (("overlap_rule",before,1),("prefix_geometry",after,0)):
            data=raw(candidate);b.write_bytes(data)
            q=subprocess.run([sys.executable,"-S","-B","-m","causal_mask_receipt",str(a),str(b),
                              "--require-plan-sha256",pin],capture_output=True,timeout=20)
            assert q.returncode==code,q.stderr
            r=json.loads(q.stdout);assert r==review(approved,data,pin)
            assert a.read_bytes()==approved and b.read_bytes()==data
            rows.append({"mode":label,"matched":r["matched"],"different_stages":len(r["different_stages"]),
                         "400_frame_active":[m.count("1") for m in candidate["samples"][5]["stage_masks"]]})
    assert rows[0]["400_frame_active"]==[202,103] and rows[1]["400_frame_active"]==[200,100]
    return {"numpy":np.__version__,"source_sha256":PIN,"synthetic_prefixes":list(lengths),"cases":rows,"model_executed":False}

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("source",type=Path);a=p.parse_args()
    print(json.dumps(replay(a.source),sort_keys=True))
