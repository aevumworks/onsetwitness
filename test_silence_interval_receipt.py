import json
from pathlib import Path
import shutil
import unittest
from itertools import product
from silence_interval_receipt import frame_from_seconds,review,zero_runs

class SilenceIntervalTests(unittest.TestCase):
    def test_exhaustive_clock_and_roster(self):
        for bits in product((0,1000),repeat=8):
            for minimum in (1,2,3,8):
                expected=[]
                for a in range(len(bits)):
                    for b in range(a+minimum,len(bits)+1):
                        if (not a or bits[a-1]) and (b==len(bits) or bits[b]) and not any(bits[a:b]):
                            expected.append((a,b))
                self.assertEqual(zero_runs(bits,minimum),expected)
        self.assertEqual(zero_runs([],1),[])
        self.assertEqual(frame_from_seconds("0.0125",8000),100)
        with self.assertRaises(ValueError): frame_from_seconds("0.00001",8000)
        expected=[(0,80),(160,240)]
        self.assertTrue(review(expected,[0,160],[80,240],320)["matched"])
        self.assertFalse(review(expected,[160],[240],320)["matched"])
        self.assertFalse(review(expected,[160,0],[80,240],320)["matched"])
        self.assertFalse(review(expected,[0,0],[80,240],320)["matched"])
        with self.assertRaises(ValueError): zero_runs([1],1)

    def test_ordered_overlap_and_unordered_fallback(self):
        from collections import Counter
        expected=[(0,1),(2,3),(4,5)]
        def oracle(a,b):
            x,y=Counter(a),Counter(b)
            return {"missing":sum((x-y).values()),"unexpected":sum((y-x).values()),
                    "ordered_match":list(a)==list(b)}
        for length in range(5):
            for starts in product(range(6),repeat=length):
                ends=tuple(5-v for v in starts)
                left=oracle([0,2,4],starts)
                right=oracle([1,3,5],ends)
                self.assertEqual(review(expected,starts,ends,6),
                    {"matched":left["ordered_match"] and right["ordered_match"],
                     "starts":left,"ends":right})
        expected=[(4*i,4*i+2) for i in range(10000)]
        starts=[a for a,b in expected]
        ends=[b for a,b in expected]
        self.assertTrue(review(expected,starts,ends,40000)["matched"])
        starts[-1]=starts[-2]
        result=review(expected,starts,ends,40000)
        self.assertEqual(result["starts"],{"missing":1,"unexpected":1,"ordered_match":False})
        for bad in (False,-1,40001):
            with self.assertRaises(ValueError):
                review(expected,starts+[bad],ends,40000)
        with self.assertRaises(ValueError):
            review(expected,[4,0,False],ends,40000)

    def test_captured_native_packetization(self):
        data=json.loads(Path(__file__).with_name("observed-silence-intervals.json").read_text())["cases"]
        self.assertEqual(len(data),12)
        self.assertEqual(sum(c["log"]["matched"] for c in data),12)
        self.assertEqual(sum(c["metadata"]["matched"] for c in data),3)
        for c in data:
            for channel in ("log","metadata"):
                actual=c[channel]
                r=review(c["expected"],actual["start"],actual["end"],c["frames"])
                self.assertEqual(r,{k:actual[k] for k in r})

    @unittest.skipUnless(shutil.which("ffmpeg"),"FFmpeg required")
    def test_native_frame_packet_controls(self):
        from replay_silence_intervals import run
        rows=run()["cases"]
        self.assertEqual(len(rows),12)
        self.assertTrue(all(c["log"]["matched"] for c in rows))
        self.assertTrue(all(c["metadata"]["matched"] for c in rows if not c["tail"] and c["packet_frames"]<=160))

if __name__=="__main__":unittest.main()
