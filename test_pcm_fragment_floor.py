import hashlib
import shutil
import struct
import subprocess
import tempfile
import unittest
import wave
from pathlib import Path
from pcm_fragment_floor import PCMFragmentFloor,PCMGrant

class PCMFragmentTests(unittest.TestCase):
    def test_every_two_part_split(self):
        raw=bytes(range(40))
        for channels in (1,2,4):
            width=2*channels
            for cut in range(1,len(raw)):
                floor=PCMFragmentFloor();g=floor.begin("fixture",channels,48000,expected_frames=len(raw)//width)
                a,x=floor.feed(g,0,raw[:cut]);b,y=floor.feed(g,1,raw[cut:])
                self.assertEqual((a,b),("accepted","accepted"))
                self.assertEqual(x+y,raw)
                self.assertEqual(floor.finish(g,2),"accepted")
                self.assertEqual(floor.receipt()["sha256"],hashlib.sha256(raw).hexdigest())
    def test_interruption_and_tail(self):
        floor=PCMFragmentFloor();old=floor.begin("same",2,48000,expected_frames=2)
        self.assertEqual(floor.feed(old,0,b"abc"),("accepted",b""))
        self.assertEqual(floor.finish(old,1),"partial_frame")
        current=floor.begin("same",2,48000,expected_frames=1)
        self.assertEqual(floor.feed(old,1,b"d"),("stale_or_closed",b""))
        self.assertEqual(floor.feed(PCMGrant(current.generation,current.owner,current.channels,current.sample_rate),0,b"abcd"),("stale_or_closed",b""))
        self.assertEqual(floor.feed(current,1,b"abcd"),("wrong_sequence",b""))
        self.assertEqual(floor.feed(current,0,b"abcde"),("excess",b""))
        self.assertEqual(floor.finish(current,0),"incomplete")
        self.assertEqual(floor.feed(current,0,b"x"),("accepted",b""))
        self.assertEqual(floor.feed(current,1,b"yzw"),("accepted",b"xyzw"))
        self.assertEqual(floor.finish(current,2),"accepted")
        self.assertEqual(floor.receipt()["frames"],1)
    @unittest.skipUnless(shutil.which("ffmpeg"),"FFmpeg required")
    def test_native_stereo_frame_identity(self):
        raw=b"".join(struct.pack("<hh",i*17-2000,1000-i*7) for i in range(257))
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"source.wav"
            subprocess.run(["ffmpeg","-v","error","-f","s16le","-ar","48000","-ac","2","-i","pipe:0","-c:a","pcm_s16le",str(p)],input=raw,check=True)
            with wave.open(str(p),"rb") as w:
                self.assertEqual((w.getnchannels(),w.getframerate(),w.getnframes()),(2,48000,257))
                approved=w.readframes(257)
            self.assertEqual(approved,raw)
            for stride in (1,3,7,31,64,127,256):
                floor=PCMFragmentFloor();g=floor.begin("fixture",2,48000,expected_frames=257)
                out=[];naive=[];chunks=0
                for i in range(0,len(approved),stride):
                    fragment=approved[i:i+stride]
                    status,frames=floor.feed(g,chunks,fragment)
                    self.assertEqual(status,"accepted")
                    out.append(frames);naive.append(fragment[:len(fragment)//4*4]);chunks+=1
                self.assertEqual(floor.finish(g,chunks),"accepted")
                self.assertEqual(b"".join(out),approved)
                self.assertEqual(b"".join(naive)==approved,stride%4==0)
