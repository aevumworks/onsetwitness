import json
import itertools
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from causal_mask_receipt import expected,review,sha
def raw(x):return json.dumps(x,sort_keys=True,separators=(",",":")).encode()
class MaskTests(unittest.TestCase):
    def test_independent_exact_causal_output_length(self):
        for padded in range(1,17):
            for valid in range(padded+1):
                for first,second in itertools.product(range(1,5),repeat=2):
                    stages=[{"kernel":5,"stride":first},{"kernel":3,"stride":second}]
                    p={"padded_frames":padded,"stages":stages,"samples":[{"id":"s","input_frames":valid}]}
                    a=list(range(padded));b=list(range(valid));out=[]
                    for step in (first,second):
                        a=a[::step];b=b[::step];out.append((len(a),len(b)))
                    self.assertEqual(expected(p)["s"],out)
    def test_cli_positions_and_count(self):
        p={"padded_frames":12,"stages":[{"kernel":5,"stride":2}],"samples":[{"id":"s","input_frames":6}]}
        a=raw(p)
        with TemporaryDirectory() as d:
            x=Path(d)/"plan";y=Path(d)/"observed";x.write_bytes(a)
            cmd=[sys.executable,"-S","-B","-m","causal_mask_receipt",str(x),str(y),"--require-plan-sha256",sha(a)]
            for mask,code in (("111000",0),("110100",1),("111100",1),("111",1),("1112",2)):
                b=raw({"samples":[{"id":"s","stage_masks":[mask]}]});y.write_bytes(b)
                q=subprocess.run(cmd,capture_output=True,timeout=10);self.assertEqual(q.returncode,code,q.stderr)
                if mask=="110100":
                    r=json.loads(q.stdout)["different_stages"][0]
                    self.assertEqual(r["expected_active"],r["observed_active"])
                    self.assertEqual(r["active_in_padding"],1)
                self.assertEqual(y.read_bytes(),b)
            self.assertEqual(subprocess.run(cmd[:-1]+["0"*64],capture_output=True,timeout=10).returncode,2)
            with self.assertRaises(ValueError):review(a,raw({"samples":[{"id":"s","stage_masks":["111000"]}]*2}),sha(a))
