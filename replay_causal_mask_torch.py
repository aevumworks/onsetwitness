"""Execute only the pinned causal convolution class with synthetic CPU tensors."""
import argparse
import ast
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess
import sys
import torch
from causal_mask_receipt import expected,review,sha
from replay_causal_mask_numpy import PIN,raw,propagated

def load_class(path):
    content=path.read_bytes()
    assert sha(content)==PIN
    module=ast.parse(content.decode("utf8"))
    matches=[node for node in module.body if isinstance(node,ast.ClassDef) and node.name=="MoonshineStreamingCausalConv1d"]
    assert len(matches)==1
    # Exact pinned source, isolate the reviewed two-method class; no imports or model.
    cls=matches[0]
    assert not cls.decorator_list and [n.name for n in cls.body if isinstance(n,ast.FunctionDef)]==["__init__","forward"]
    scope={"torch":torch,"nn":torch.nn}
    exec(compile(ast.Module(body=[cls],type_ignores=[]),str(path),"exec"),scope)
    return scope[cls.name]

def bits(mask):return ["".join("1" if x else "0" for x in row) for row in mask.tolist()]
def replay(path):
    torch.set_num_threads(1)
    cls=load_class(path)
    lengths=(0,1,4,5,399,400,401,2200);padded=2200
    stages=[{"kernel":5,"stride":2},{"kernel":5,"stride":2}]
    plan={"padded_frames":padded,"stages":stages,"samples":[{"id":f"s{i}","input_frames":n} for i,n in enumerate(lengths)]}
    expected_masks=expected(plan);approved=raw(plan);pin=sha(approved)
    layers=[cls(1,2,5,stride=2),cls(2,1,5,stride=2)]
    for layer in layers:
        layer.eval()
        with torch.no_grad():layer.weight.fill_(0.25);layer.bias.zero_()
    valid=torch.tensor(lengths,dtype=torch.int64);mask=torch.arange(padded)[None,:]<valid[:,None]
    inputs=mask[:,None,:].to(torch.float32)
    cases=[]
    with torch.no_grad(),TemporaryDirectory() as d:
        a=Path(d)/"plan";b=Path(d)/"observed";a.write_bytes(approved)
        for mode in ("actual_class","explicit_prefix"):
            current=inputs.clone();active=mask.clone();observed=[[] for _ in lengths]
            for index,layer in enumerate(layers):
                if mode=="actual_class":
                    current,active=layer(current,active)
                else:
                    current,_=layer(current,None)
                    next_valid=torch.tensor([expected_masks[f"s{i}"][index][1] for i in range(len(lengths))])
                    active=torch.arange(current.shape[-1])[None,:]<next_valid[:,None]
                    current=current*active[:,None,:]
                for dest,mask_bits in zip(observed,bits(active)):dest.append(mask_bits)
            if mode=="actual_class":
                for n,stages_seen in zip(lengths,observed):assert stages_seen==propagated(n,padded,stages)
            accepted=mode=="explicit_prefix"
            payload=raw({"samples":[{"id":f"s{i}","stage_masks":m} for i,m in enumerate(observed)]})
            b.write_bytes(payload)
            q=subprocess.run([sys.executable,"-S","-B","-m","causal_mask_receipt",str(a),str(b),
                              "--require-plan-sha256",pin],capture_output=True,timeout=20)
            r=review(approved,payload,pin);assert q.returncode==int(not accepted) and json.loads(q.stdout)==r
            # Unpadded class uses the actual same layer weights without the mask.
            prefix_equal=0
            for i,n in enumerate(lengths):
                if not n:continue
                unpadded=inputs[i:i+1,:,:n].clone()
                for layer in layers:unpadded,_=layer(unpadded,None)
                expected_length=expected_masks[f"s{i}"][-1][1]
                assert unpadded.shape[-1]==expected_length
                prefix_equal+=int(torch.equal(unpadded[0],current[i,:,:expected_length]))
            cases.append({"mode":mode,"receipt_matches":r["matched"],"different_stages":len(r["different_stages"]),
                          "400_frame_active":[m.count("1") for m in observed[5]],"valid_prefix_activation_matches":prefix_equal})
            assert prefix_equal==len(lengths)-1
            assert a.read_bytes()==approved and b.read_bytes()==payload
    assert cases[0]["400_frame_active"]==[202,103] and cases[1]["400_frame_active"]==[200,100]
    return {"torch":torch.__version__,"device":"cpu","source_sha256":PIN,"synthetic_prefixes":list(lengths),
            "class_executed":True,"model_weights_loaded":False,"cases":cases}
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("source",type=Path);a=p.parse_args()
    print(json.dumps(replay(a.source),sort_keys=True))
