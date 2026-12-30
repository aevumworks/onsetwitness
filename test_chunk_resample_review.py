import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import wave
import struct
import unittest

from chunk_resample_review import compare, _difference_statistics


def synthetic(count):
    # Deterministic bounded calibration signal; no musical content.
    return struct.pack("<"+"h"*count,*[((i*7919+1234)%16001)-8000 for i in range(count)])


class ChunkResampleTests(unittest.TestCase):
    def test_bounds_before_ffmpeg(self):
        for args in ((b"",44100,48000,1),(b"x",44100,48000,1),
                     (b"\0\0"*65,44100,48000,1),(b"\0\0",0,48000,1)):
            with self.subTest(args=args), self.assertRaises(ValueError):
                compare(*args)

    def test_block_skip_matches_direct_pcm_reference(self):
        import random
        rng=random.Random(971)
        for count in (1,4095,4096,4097,8193):
            a=[rng.randrange(-32768,32768) for _ in range(count)]
            for edits in ([],[0,count-1],list(range(0,count,101))):
                b=a.copy()
                for i in edits:b[i]=-32768 if a[i]!=-32768 else 32767
                raw_a=struct.pack("<"+"h"*count,*a)
                raw_b=struct.pack("<"+"h"*count,*b)
                deltas=[abs(x-y) for x,y in zip(a,b)]
                for cuts in ([],[count//2],[0,count], [min(4096,count)]):
                    for aligned in (True,False):
                        rows=[{"observed_join_cut":x,"cut_delta_samples":"0" if aligned else "1/2"} for x in cuts]
                        outside=(sum(d!=0 and min(abs(i-c) for c in cuts)>64
                                     for i,d in enumerate(deltas)) if aligned and cuts else None)
                        self.assertEqual(_difference_statistics(raw_a,raw_b,rows),
                                         (sum(x!=0 for x in deltas),max(deltas),outside))
        self.assertEqual(_difference_statistics(b"\0\0",b"",[]),(None,None,None))

    @unittest.skipUnless(shutil.which("ffmpeg"),"requires FFmpeg")
    def test_native_equal_length_reset_and_fractional_cut_drift(self):
        aligned=compare(synthetic(1470*20),44100,48000,1470)
        self.assertEqual((aligned["whole_samples"],aligned["joined_samples"]),(32000,32000))
        self.assertTrue(all(row["cut_delta_samples"]=="0" for row in aligned["cuts"]))
        self.assertFalse(aligned["pcm_exact"])
        self.assertGreater(aligned["different_ordinal_samples_if_equal_length"],0)
        self.assertEqual(aligned["different_samples_outside_64_of_aligned_cuts"],0)
        fractional=compare(synthetic(1001*20),44100,48000,1001)
        self.assertEqual((fractional["whole_samples"],fractional["joined_samples"]),(21791,21800))
        self.assertEqual(fractional["length_delta_samples"],9)
        self.assertIsNone(fractional["different_ordinal_samples_if_equal_length"])
        self.assertFalse(fractional["pcm_exact"])
        control=compare(synthetic(1470*20),44100,48000,1470*20)
        self.assertTrue(control["pcm_exact"])
        self.assertEqual(control["different_ordinal_samples_if_equal_length"],0)


    @unittest.skipUnless(shutil.which("ffmpeg"),"requires FFmpeg")
    def test_cli_wav_unchanged_and_exit(self):
        program=Path(__file__).with_name("chunk_resample_review.py")
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/"测试 input.wav"
            with wave.open(str(path),"wb") as f:
                f.setnchannels(1);f.setsampwidth(2);f.setframerate(44100)
                f.writeframes(synthetic(1470*3))
            original=path.read_bytes()
            for size,expected in ((1470,1),(4410,0),(0,2)):
                p=subprocess.run([sys.executable,str(program),str(path),
                                  "--chunk-samples",str(size)],
                                 capture_output=True,text=True,timeout=30)
                self.assertEqual(p.returncode,expected,p.stderr)
                self.assertEqual(path.read_bytes(),original)
                if expected!=2:
                    self.assertEqual(json.loads(p.stdout)["pcm_exact"],expected==0)
