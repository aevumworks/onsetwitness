"""Actual local FFmpeg with authored nonmusical noise, no external audio."""
from fractions import Fraction
from pathlib import Path
import random
import shutil
import struct
import subprocess
from tempfile import TemporaryDirectory
import unittest
import wave

from mono_sum_review import assess,inspect


def fixture(mode):
    rng=random.Random(42)
    part=[rng.choice([-1,1])*rng.randrange(100,6000) for _ in range(2048)]
    left=part*2
    right=[l if mode=="same" or mode=="half" and i<2048 else -l for i,l in enumerate(left)]
    return b"".join(struct.pack("<hh",l,r) for l,r in zip(left,right)),left


class MonoSumReviewTests(unittest.TestCase):
    def test_exact_energy_and_local_blocks(self):
        for name,ratio,low,first in [("same","1",0,None),("opposite","0",2,0),("half","1/2",1,2048)]:
            raw,left=fixture(name);r=assess(raw,2048,Fraction(1,4))
            self.assertEqual(r["left_sample_square_sum"],sum(v*v for v in left))
            self.assertEqual(r["left_sample_square_sum"],r["right_sample_square_sum"])
            self.assertEqual(r["mean_channel_power_ratio_retained"],ratio)
            self.assertEqual(r["blocks_below"],low)
            self.assertEqual(r["first_below_start_frame"],first)
        silence=assess(b"\0"*12,2,Fraction(1,4))
        self.assertEqual(silence["silent_blocks"],2)
        self.assertIsNone(silence["mean_channel_power_ratio_retained"])

    def test_exact_block_ratio_against_fraction_oracle(self):
        rng = random.Random(753)
        pairs = [(0, 0), (-32768, 32767), (-32768, -32768)]
        pairs += [(rng.randrange(-32768, 32768), rng.randrange(-32768, 32768))
                  for _ in range(377)]
        raw = b"".join(struct.pack("<hh", *pair) for pair in pairs)
        for width in (1, 2, 3, 7, 32, 379, 380, 381, 1024):
            ratios = []
            for start in range(0, len(pairs), width):
                block = pairs[start:start+width]
                denom = 2*sum(a*a+b*b for a,b in block)
                ratios.append(Fraction(sum((a+b)**2 for a,b in block), denom)
                              if denom else None)
            for threshold in (Fraction(0), Fraction(1), Fraction(1,4),
                              Fraction(1,2), .25, .1, 0, 1):
                got = assess(raw, width, threshold)
                low = [i for i,v in enumerate(ratios) if v is not None and v<threshold]
                valid = [v for v in ratios if v is not None]
                self.assertEqual(got["blocks_below"],len(low))
                self.assertEqual(got["first_below_start_frame"],low[0]*width if low else None)
                self.assertEqual(got["minimum_non_silent_block_ratio"],str(min(valid)))
                self.assertEqual(got["silent_blocks"],ratios.count(None))
                self.assertEqual(got["blocks"],len(ratios))

    def test_silent_blocks_and_partial_tail_exact(self):
        pairs=[(0,0)]*256+[(32767,-32768)]+[(0,0)]*383+[(0,1)]
        raw=b"".join(struct.pack("<hh",*pair) for pair in pairs)
        for width in (1,127,128,129,256,512,1024):
            blocks=[pairs[i:i+width] for i in range(0,len(pairs),width)]
            ratios=[Fraction(sum((l+r)**2 for l,r in b),2*sum(l*l+r*r for l,r in b))
                    if any(l or r for l,r in b) else None for b in blocks]
            for threshold in (Fraction(0),Fraction(1,4),Fraction(1),0.25):
                got=assess(raw,width,threshold)
                valid=[r for r in ratios if r is not None]
                low=[i for i,r in enumerate(ratios) if r is not None and r<threshold]
                self.assertEqual(got["silent_blocks"],ratios.count(None))
                self.assertEqual(got["blocks"],len(blocks))
                self.assertEqual(got["blocks_below"],len(low))
                self.assertEqual(got["first_below_start_frame"],low[0]*width if low else None)
                self.assertEqual(got["minimum_non_silent_block_ratio"],str(min(valid)))
                self.assertEqual(got["left_sample_square_sum"],sum(l*l for l,r in pairs))
                self.assertEqual(got["right_sample_square_sum"],sum(r*r for l,r in pairs))
    @unittest.skipUnless(shutil.which("ffmpeg"),"requires FFmpeg")
    def test_real_mono_conversion(self):
        with TemporaryDirectory() as t:
            for mode in ("same","opposite","half"):
                raw,left=fixture(mode);path=Path(t)/(mode+".wav")
                with wave.open(str(path),"wb") as f:
                    f.setnchannels(2);f.setsampwidth(2);f.setframerate(48000);f.writeframes(raw)
                before=path.read_bytes()
                receipt=inspect(path,2048,Fraction(1,4))
                expected=[l if mode=="same" or mode=="half" and i<2048 else 0 for i,l in enumerate(left)]
                for opt in (["-ac","1"],["-af","pan=mono|c0=0.5*c0+0.5*c1"]):
                    q=subprocess.check_output(["ffmpeg","-v","error","-i",str(path),*opt,"-c:a","pcm_s16le","-f","s16le","pipe:1"])
                    self.assertEqual([v[0] for v in struct.iter_unpack("<h",q)],expected)
                    self.assertEqual(Fraction(sum(v*v for v in expected),sum(l*l for l in left)),Fraction(receipt["mean_channel_power_ratio_retained"]))
                self.assertEqual(path.read_bytes(),before)
