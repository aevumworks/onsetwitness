"""Small independent controls for alignment assumptions and interior extrema."""
import json
from fractions import Fraction as F
from onset import audit,compare

def report():
    a,b=[4096,4096,12288],[8192,8192,16384]
    shared=compare(a,b,2,0,1,0,1,"shared_offset")
    independent=compare(a,b,2,0,1,0,1,"independent_offsets")
    assert (shared["min_b_minus_a"],shared["max_b_minus_a"])==(F(3,64),F(5,64))
    assert (independent["min_b_minus_a"],independent["max_b_minus_a"])==(F(-1,64),F(9,64))
    tape=[16384,0,0,-16384]
    endpoints=[audit(tape,2,k,k,"1/16")["classification"] for k in (0,2)]
    middle=audit(tape,2,0,2,"1/16")
    assert endpoints==["all_at_or_above"]*2
    assert middle["classification"]=="alignment_sensitive" and middle["min_start"]==1
    return dict(shared=shared,independent=independent,
                endpoints_only=endpoints,all_allowed_starts=middle)

if __name__=="__main__":
    print(json.dumps(report(),default=str,sort_keys=True,indent=2))
