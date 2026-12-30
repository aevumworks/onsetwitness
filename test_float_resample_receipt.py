import json
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest

from float_resample_receipt import nonfinite_ranges,native_resample,review
from test_float_wave_receipt import fixture,word


class FloatResampleTests(unittest.TestCase):
    def test_channel_runs_and_bounds(self):
        nan=float("nan")
        raw=struct.pack("<10f",nan,0,nan,nan,0,nan,nan,0,nan,0)
        r=nonfinite_ranges(raw,32,2)
        self.assertEqual(r["nonfinite_samples"],6)
        self.assertEqual(r["channels"][0]["runs"],[[0,2],[3,5]])
        self.assertEqual(r["channels"][1]["runs"],[[1,3]])
        many=struct.pack("<600f",*([nan,0.]*300))
        s=nonfinite_ranges(many,32,1)["channels"][0]
        self.assertEqual((s["run_count"],len(s["runs"]),s["ranges_truncated"]),(300,256,True))
        with self.assertRaises(ValueError):nonfinite_ranges(raw[:-1],32,2)

    @unittest.skipUnless(shutil.which("ffmpeg"),"optional native FFmpeg")
    def test_actual_single_nan_resampling_spreads_and_integer_masks(self):
        source=[.125]*1024;source[512]=float("nan")
        finite=[.125]*1024
        raw=fixture([word(x) for x in source])
        okay=fixture([word(x) for x in finite])
        rows=[]
        for target in (48000,44100,96000):
            result=review(raw,target);control=review(okay,target)
            self.assertEqual(result["source"]["nonfinite_samples"],1)
            self.assertFalse(result["matched"])
            self.assertTrue(control["matched"])
            self.assertEqual(result["output"]["frames"],control["output"]["frames"])
            bad=result["output"]["nonfinite_samples"]
            if target==48000:self.assertEqual(bad,1)
            else:self.assertGreater(bad,1)
            # Explicitly convert the observed float result in a second native stage.
            native=native_resample(struct.pack("<1024f",*source),32,1,48000,target)
            self.assertEqual(nonfinite_ranges(native,32,1),result["output"])
            pcm=subprocess.check_output(["ffmpeg","-v","error","-nostdin","-f","f32le","-ar",str(target),
                           "-ac","1","-i","pipe:0","-f","s16le","pipe:1"],input=native,timeout=20)
            vals=[v[0] for v in struct.iter_unpack("<h",pcm)]
            self.assertEqual(len(vals),result["output"]["frames"])
            positions=[i for start,end in result["output"]["channels"][0]["runs"] for i in range(start,end)]
            self.assertEqual(len(positions),bad)
            rows.append({"rate":target,"frames":len(vals),"input_nonfinite":1,"output_nonfinite":bad,
                         "runs":result["output"]["channels"][0]["runs"],
                         "integer_values_at_bad_positions":sorted({vals[i] for i in positions}),
                         "finite_control_nonfinite":control["output"]["nonfinite_samples"]})
        # Same-channel resampling without remix: left contamination never becomes right.
        stereo=[v for x in source for v in (x,.25)]
        r=review(fixture([word(x) for x in stereo],channels=2),96000)
        self.assertGreater(r["output"]["channels"][0]["nonfinite_samples"],1)
        self.assertEqual(r["output"]["channels"][1]["nonfinite_samples"],0)
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"numeric.wav";p.write_bytes(raw)
            cmd=[sys.executable,"-B","float_resample_receipt.py",str(p),"--target-rate","96000"]
            proc=subprocess.run(cmd,capture_output=True,text=True,timeout=30)
            self.assertEqual(proc.returncode,1,proc.stderr)
            self.assertEqual(json.loads(proc.stdout),review(raw,96000))
            self.assertEqual(p.read_bytes(),raw)
            p.write_bytes(okay)
            self.assertEqual(subprocess.run(cmd,capture_output=True,timeout=30).returncode,0)
        print(json.dumps({"mono":rows,"stereo_output":r["output"]},sort_keys=True))

    def test_finite_block_fast_path_preserves_nonfinite_channel_ranges(self):
        import math
        from itertools import groupby
        for bits,fmt in ((32,"<f"),(64,"<d")):
            for channels in (1,2):
                block=65536//(bits//8)//channels
                frames=block*3+3
                for mode in ("finite","mixed","dense"):
                    values=[-0.0 if i%2 else 0.125 for i in range(frames*channels)]
                    if mode=="mixed":
                        for f in (0,block-1,block,2*block+1,frames-1):
                            values[f*channels]=float("nan")
                        for f in range(block-2,block+2):
                            values[f*channels+channels-1]=float("inf")
                    elif mode=="dense":
                        for f in range(0,frames,2):
                            values[f*channels]=float("-inf")
                    raw=b"".join(struct.pack(fmt,v) for v in values)
                    got=nonfinite_ranges(raw,bits,channels)
                    rows=[]
                    for c in range(channels):
                        indices=[i for i in range(frames) if not math.isfinite(values[i*channels+c])]
                        spans=[]
                        for _,g in groupby(enumerate(indices),lambda p:p[1]-p[0]):
                            run=[v for _,v in g];spans.append([run[0],run[-1]+1])
                        rows.append({"channel_zero_based":c,"nonfinite_samples":len(indices),"run_count":len(spans),
                                     "runs":spans[:256],"ranges_truncated":len(spans)>256})
                    self.assertEqual(got,{"frames":frames,"nonfinite_samples":sum(r["nonfinite_samples"] for r in rows),"channels":rows})
