import hashlib
import json
from pathlib import Path
import shutil
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
import wave
from wave_loop_receipt import compare,inspect

# Original nonmusical, deterministic pulse/test samples.
PCM=struct.pack("<8000h",*(12000 if i%523==0 else -8000 if i%541==0 else 0 for i in range(8000)))


def chunk(kind,data):
    return kind+struct.pack("<I",len(data))+data+(b"\0" if len(data)%2 else b"")


def fixture(p,kind=0,start=1000,end=2999,plays=0,duplicate=False,fraction=0,smpl=True,channels=1,ident=7):
    fmt=struct.pack("<HHIIHH",1,channels,8000,16000*channels,2*channels,16)
    data=PCM if channels==1 else b"".join(PCM[i:i+2]+b"\0\0" for i in range(0,len(PCM),2))
    sampler=struct.pack("<9I",0,0,125000,60,0,0,0,1,0)+struct.pack("<6I",ident,kind,start,end,fraction,plays)
    body=b"WAVE"+chunk(b"fmt ",fmt)+chunk(b"data",data)
    if smpl:body+=chunk(b"smpl",sampler)
    if duplicate:body+=chunk(b"smpl",sampler)
    p.write_bytes(b"RIFF"+struct.pack("<I",len(body))+body)


class WaveLoopTests(unittest.TestCase):
    def test_declaration_controls(self):
        with TemporaryDirectory() as tmp:
            a=Path(tmp)/"a.wav";b=Path(tmp)/"b.wav";fixture(a)
            for options,match in [({},True),({"end":3000},False),({"start":1001},False),
                                  ({"kind":1},False),({"plays":3},False),({"smpl":False},False)]:
                fixture(b,**options);r=compare(a,b)
                self.assertEqual(r["matches"],match)
                self.assertTrue(r["same_pcm"])
                self.assertEqual(r["same_sampler"],match)
                self.assertEqual(r["expected"]["sampler"]["loops"][0]["length_frames"],2000)
            fixture(a,channels=2);fixture(b,channels=2)
            stereo=compare(a,b)
            self.assertTrue(stereo["matches"])
            self.assertEqual(stereo["expected"]["sample_frames"],8000)
            self.assertEqual(stereo["expected"]["channels"],2)
            self.assertEqual(stereo["expected"]["sampler"]["loops"][0]["length_frames"],2000)
            for options in ({"end":8000},{"duplicate":True},{"fraction":1},{"kind":3}):
                fixture(b,**options)
                with self.assertRaises(ValueError):inspect(b)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"native FFmpeg required")
    def test_native_stream_copy_loop_declaration_loss(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp);a=root/"reference.wav";b=root/"copy.wav";fixture(a)
            original=a.read_bytes()
            subprocess.run(["ffmpeg","-nostdin","-v","error","-i",str(a),"-map","0:a:0","-c","copy",str(b)],
                           check=True,timeout=30)
            before=b.read_bytes()
            def raw(p):
                return subprocess.check_output(["ffmpeg","-nostdin","-v","error","-i",str(p),"-f","s16le","-"],
                                               timeout=30)
            self.assertEqual(raw(a),PCM);self.assertEqual(raw(b),PCM)
            for p in (a,b):
                with wave.open(str(p),"rb") as w:self.assertEqual(w.readframes(w.getnframes()),PCM)
            r=compare(a,b)
            self.assertTrue(r["same_pcm"]);self.assertFalse(r["same_sampler"])
            self.assertIsNone(r["received"]["sampler"])
            pin=hashlib.sha256(original).hexdigest()
            script=str(Path(__file__).with_name("wave_loop_receipt.py"))
            for received,pin_value,status in ((a,pin,0),(b,pin,1),(b,"0"*64,2)):
                result=subprocess.run([sys.executable,script,str(a),str(received),"--require-approved-sha256",pin_value],
                                      capture_output=True,timeout=30)
                self.assertEqual(result.returncode,status,result.stderr)
                if status!=2:self.assertEqual(json.loads(result.stdout),compare(a,received,pin))
            self.assertEqual(a.read_bytes(),original);self.assertEqual(b.read_bytes(),before)
            print("Native FFmpeg stream copy: 8,000 identical PCM frames, authored 2,000-frame infinite loop removed")
