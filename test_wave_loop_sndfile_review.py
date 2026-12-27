import ctypes.util
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from test_wave_loop_receipt import fixture
from wave_loop_receipt import compare
from wave_loop_sndfile_review import review


@unittest.skipUnless(ctypes.util.find_library("sndfile") and shutil.which("ffmpeg"),
                     "native libsndfile and FFmpeg required")
class NativeSamplerProjectionTests(unittest.TestCase):
    def test_native_loop_endpoints_modes_and_lost_identity(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp);reference=root/"reference.wav";fixture(reference)
            paths=[reference]
            for name,args in [("alternating",{"kind":1}),("backward",{"kind":2,"plays":3}),
                              ("changed_end",{"end":3000}),("stereo",{"channels":2}),("changed_id",{"ident":8})]:
                p=root/(name+".wav");fixture(p,**args);paths.append(p)
            copy=root/"copy.wav"
            subprocess.run(["ffmpeg","-nostdin","-v","error","-i",str(reference),"-c","copy",str(copy)],
                           check=True,timeout=30);paths.append(copy)
            script=str(Path(__file__).with_name("wave_loop_sndfile_review.py"))
            original={p:p.read_bytes() for p in paths}
            outcomes={}
            for p in paths:
                r=review(p);self.assertTrue(r["matches"],p.name)
                self.assertEqual(r["source_sha256"],hashlib.sha256(original[p]).hexdigest())
                run=subprocess.run([sys.executable,script,str(p)],capture_output=True,timeout=15)
                self.assertEqual(run.returncode,0,run.stderr)
                self.assertEqual(json.loads(run.stdout),r)
                outcomes[p.stem]=r["native"]
            self.assertEqual(outcomes["reference"]["loops"],[{"type":0,"start_frame":1000,"end_frame_exclusive":3000,"play_count":0}])
            self.assertEqual(outcomes["changed_end"]["loops"][0]["end_frame_exclusive"],3001)
            self.assertEqual(outcomes["alternating"]["loops"][0]["type"],1)
            self.assertEqual(outcomes["backward"]["loops"][0]["type"],2)
            self.assertEqual(outcomes["backward"]["loops"][0]["play_count"],3)
            self.assertEqual(outcomes["stereo"]["channels"],2)
            self.assertEqual(outcomes["stereo"]["sample_frames"],8000)
            self.assertFalse(outcomes["copy"]["native_instrument"])
            self.assertEqual(outcomes["reference"],outcomes["changed_id"])
            raw=compare(reference,root/"changed_id.wav")
            self.assertTrue(raw["same_pcm"]);self.assertFalse(raw["same_sampler"])
            self.assertFalse(compare(reference,copy)["matches"])
            self.assertEqual(original,{p:p.read_bytes() for p in paths})
            print("Native",outcomes["reference"]["native_version"],": seven loop views; inclusive→exclusive and ID loss verified")
