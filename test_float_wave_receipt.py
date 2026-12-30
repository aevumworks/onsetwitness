import json
import math
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest

from float_wave_receipt import audit,FLOAT_GUID


def chunk(tag,data):
    return tag+struct.pack("<I",len(data))+data+(b"\0" if len(data)&1 else b"")


def fixture(words,bits=32,channels=1,extensible=False):
    size=bits//8
    fmt=struct.pack("<HHIIHH",65534 if extensible else 3,channels,48000,48000*channels*size,channels*size,bits)
    fmt+=struct.pack("<HHI",22,bits,0)+FLOAT_GUID if extensible else struct.pack("<H",0)
    raw=b"".join(struct.pack("<I" if bits==32 else "<Q",w) for w in words)
    chunks=chunk(b"fmt ",fmt)+chunk(b"fact",struct.pack("<I",len(words)//channels))+chunk(b"data",raw)
    return b"RIFF"+struct.pack("<I",len(chunks)+4)+b"WAVE"+chunks


def word(value,bits=32):
    return struct.unpack("<I" if bits==32 else "<Q",struct.pack("<f" if bits==32 else "<d",value))[0]


class FloatWaveTests(unittest.TestCase):
    def test_exact_categories_and_format_bounds(self):
        values=[0.,.5,-.5,float("nan"),float("inf"),-float("inf"),1.25,-1.25,-0.,1.,-1.]
        for bits in (32,64):
            words=[word(x,bits) for x in values]+[1]
            for ext in (False,True):
                raw=fixture(words,bits,2,ext);r=audit(raw)
                self.assertEqual(r["frames"],6)
                self.assertEqual(r["nonfinite_samples"],3)
                self.assertEqual(r["categories"],{"nan":1,"positive_infinity":1,"negative_infinity":1,
                    "finite_over_unity":2,"negative_zero":1,"subnormal":1})
                self.assertEqual(r["first_occurrence"]["nan"],{"frame_zero_based":1,"channel_zero_based":1})
                with self.assertRaises(ValueError):audit(raw[:-1])
                extra=chunk(b"data",b"\0"*8)
                duplicate=raw+extra
                duplicate=duplicate[:4]+struct.pack("<I",len(duplicate)-8)+duplicate[8:]
                with self.assertRaises(ValueError):audit(duplicate)
                broken=bytearray(raw);fact=raw.index(b"fact");struct.pack_into("<I",broken,fact+8,99)
                with self.assertRaises(ValueError):audit(bytes(broken))
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/"fixture.wav"
            for values,extra,code in (([.5],[],0),([1.,-1.],["--require-within-unity"],0),([1.25],[],0),([1.25],["--require-within-unity"],1),
                                      ([float("nan")],[],1)):
                raw=fixture([word(x) for x in values]);path.write_bytes(raw)
                p=subprocess.run([sys.executable,"-B","float_wave_receipt.py",str(path),*extra],capture_output=True,text=True)
                self.assertEqual(p.returncode,code,p.stderr)
                self.assertEqual(json.loads(p.stdout)["matched"],code==0)
                self.assertEqual(path.read_bytes(),raw)
            path.write_bytes(b"bad")
            p=subprocess.run([sys.executable,"-B","float_wave_receipt.py",str(path)],capture_output=True,text=True)
            self.assertEqual(p.returncode,2);self.assertEqual(p.stdout,"")

    def test_zero_block_skip_keeps_exact_first_positions(self):
        for bits in (32,64):
            block=65536//(bits//8)
            for channels in (1,2):
                n=block*3+2
                words=[0]*n
                all_zero=audit(fixture(words,bits,channels))
                self.assertEqual(sum(all_zero["categories"].values()),0)
                self.assertEqual(all_zero["first_occurrence"],{})
                events=[
                    ("negative_zero",block-1,word(-0.,bits)),
                    ("subnormal",block,1),
                    ("finite_over_unity",block+1,word(-1.25,bits)),
                    ("positive_infinity",2*block,word(float("inf"),bits)),
                    ("negative_infinity",2*block+1,word(-float("inf"),bits)),
                    ("nan",n-1,word(float("nan"),bits)),
                ]
                for _,i,w in events:words[i]=w
                words[n-2]=word(-0.,bits)
                r=audit(fixture(words,bits,channels,True))
                self.assertEqual(r["nonfinite_samples"],3)
                self.assertEqual(r["categories"],{cat:2 if cat=="negative_zero" else 1 for cat,_,_ in events})
                self.assertEqual(r["first_occurrence"],{cat:{"frame_zero_based":i//channels,"channel_zero_based":i%channels}
                                                        for cat,i,_ in events})

    @unittest.skipUnless(shutil.which("ffmpeg"),"optional native FFmpeg")
    def test_actual_native_silent_float_blocks(self):
        with tempfile.TemporaryDirectory() as td:
            for bits in (32,64):
                p=Path(td)/f"silence-{bits}.wav"
                subprocess.run(["ffmpeg","-v","error","-nostdin","-f","lavfi",
                                "-i","anullsrc=r=48000:cl=stereo","-t","0.5",
                                "-c:a",f"pcm_f{bits}le",str(p)],check=True,timeout=20)
                raw=p.read_bytes();r=audit(raw)
                self.assertEqual((r["format_bits"],r["frames"],r["samples"]),(bits,24000,48000))
                self.assertEqual(sum(r["categories"].values()),0)
                self.assertEqual(r["first_occurrence"],{})
                self.assertEqual(p.read_bytes(),raw)

    @unittest.skipUnless(shutil.which("ffmpeg"),"optional native FFmpeg")
    def test_actual_float_to_integer_hides_nonfinite_categories(self):
        values=[0.,.5,-.5,float("nan"),float("inf"),-float("inf"),1.25,-1.25,-0.,1.,-1.]
        raw=fixture([word(v) for v in values]);categories=audit(raw)
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"numeric.wav";p.write_bytes(raw)
            cmd=["ffmpeg","-v","error","-nostdin","-i",str(p),"-f"]
            floated=subprocess.run(cmd+["f32le","-"],capture_output=True,check=True,timeout=20)
            integer=subprocess.run(cmd+["s16le","-"],capture_output=True,check=True,timeout=20)
            a=struct.unpack("<"+"f"*len(values),floated.stdout)
            b=struct.unpack("<"+"h"*len(values),integer.stdout)
            self.assertEqual(sum(not math.isfinite(x) for x in a),3)
            self.assertTrue(math.isnan(a[3]) and a[4]==float("inf") and a[5]==-float("inf"))
            self.assertEqual((b[0],b[1],b[2],b[6],b[7]),(0,16384,-16384,32767,-32768))
            self.assertEqual(categories["nonfinite_samples"],3)
            # No integer representation can preserve NaN or infinity categorically.
            self.assertTrue(all(type(x)is int for x in b))
            self.assertEqual(p.read_bytes(),raw)
            print(json.dumps({"native_float_nonfinite":3,"native_integer_samples":len(b),
                              "nonfinite_positions_integer_values":list(b[3:6]),
                              "source_unchanged":True,"integer_exit":integer.returncode}))
