import random
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import wave
from opus_gain_receipt import tag_gains, review
from opus_boundary_receipt import command, pages, ogg_crc

class OpusGainTests(unittest.TestCase):
    def test_literal_gain_presence_and_invalid_duplicates(self):
        def tags(*fields):
            return b"OpusTags"+struct.pack("<II",0,len(fields))+b"".join(struct.pack("<I",len(f))+f for f in fields)
        self.assertEqual(tag_gains(tags()),{"R128_TRACK_GAIN":None,"R128_ALBUM_GAIN":None})
        self.assertEqual(tag_gains(tags(b"r128_track_gain=0",b"R128_ALBUM_GAIN=-1536")),
                         {"R128_TRACK_GAIN":0,"R128_ALBUM_GAIN":-1536})
        for packet in (tags(b"R128_TRACK_GAIN=1",b"r128_track_gain=2"),tags(b"R128_TRACK_GAIN=32768"),
                       tags(b"R128_TRACK_GAIN=1.5"),tags(b"R128_ALBUM_GAIN=-32769"),tags(b"R128_TRACK_GAIN=2")[:-1]):
            with self.assertRaises(ValueError):tag_gains(packet)
    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"native optional")
    def test_native_remux_tags_preserve_samples_but_change_gain_declaration(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);source=root/"noise.wav";ref=root/"ref.ogg"
            rng=random.Random(30)
            with wave.open(str(source),"wb") as f:
                f.setparams((1,2,48000,0,"NONE","not compressed"))
                f.writeframes(struct.pack("<48000h",*[rng.randint(-1000,1000) for _ in range(48000)]))
            command("ffmpeg","-v","error","-i",source,"-c:a","libopus","-b:a","64k",ref)
            raw=ref.read_bytes()
            for label,tag,value in (("copy",None,None),("plus","R128_TRACK_GAIN",1536),
                                     ("zero","R128_TRACK_GAIN",0),("album","R128_ALBUM_GAIN",-1536)):
                out=root/(label+".ogg")
                args=["ffmpeg","-v","error","-i",str(ref),"-c:a","copy"]
                if tag:args+=["-metadata",f"{tag}={value}"]
                subprocess.run(args+[str(out)],check=True,capture_output=True,timeout=20)
                r=review(ref,out)
                self.assertTrue(r["native_pcm_and_boundary"])
                self.assertTrue(r["packet_payloads_match"])
                self.assertTrue(r["decoded_pcm_matches"])
                self.assertEqual(r["matched"],tag is None)
                if tag:self.assertEqual(r["delivery_gain"][tag],value)
                cli=subprocess.run([sys.executable,"-S","-B",str(Path(__file__).with_name("opus_gain_receipt.py")),
                                   str(ref),str(out)],capture_output=True,text=True,timeout=30)
                self.assertEqual(cli.returncode,int(tag is not None),cli.stderr)
            altered=root/"header-gain.ogg"
            pp=pages(raw);first=pp[0]
            struct.pack_into("<h",first,27+first[26]+16,-1536)
            first[22:26]=b"\0"*4
            struct.pack_into("<I",first,22,ogg_crc(first))
            altered.write_bytes(b"".join(pp))
            r=review(ref,altered)
            self.assertEqual(r["delivery_gain"]["output_gain_q78"],-1536)
            self.assertTrue(r["packet_payloads_match"])
            self.assertFalse(r["decoded_pcm_matches"])
            self.assertFalse(r["matched"])
            self.assertEqual(ref.read_bytes(),raw)
