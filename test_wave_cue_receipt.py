import json
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from wave_cue_receipt import compare,inspect


def chunk(kind,data):
    return kind+struct.pack("<I",len(data))+data+(b"\0" if len(data)%2 else b"")


def fixture(path,offset=1000,label="Intro",duplicate=False):
    fmt=struct.pack("<HHIIHH",1,1,8000,16000,2,16)
    data=b"\0"*16000
    entries=[(1,offset),(2,2000)]
    if duplicate:entries.append((1,offset))
    cues=struct.pack("<I",len(entries))+b"".join(struct.pack("<II4sIII",i,p,b"data",0,0,p) for i,p in entries)
    labels=b"adtl"+b"".join(chunk(b"labl",struct.pack("<I",i)+s.encode()+b"\0") for i,s in [(1,label),(2,"Cut")])
    body=b"WAVE"+chunk(b"fmt ",fmt)+chunk(b"cue ",cues)+chunk(b"LIST",labels)+chunk(b"data",data)
    path.write_bytes(b"RIFF"+struct.pack("<I",len(body))+body)


class WaveCueReceiptTest(unittest.TestCase):
    def test_same_pcm_changed_label_or_offset(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);a=root/"a.wav";b=root/"b.wav";fixture(a)
            for off,label,match in [(1000,"Intro",True),(1001,"Intro",False),(1000,"Other",False)]:
                fixture(b,off,label)
                r=compare(a,b)
                self.assertTrue(r["same_pcm"])
                self.assertEqual(r["matches"],match)
            fixture(b,duplicate=True)
            with self.assertRaises(ValueError):inspect(b)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"native FFmpeg required")
    def test_actual_ffmpeg_stream_copy_loses_cues(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);a=root/"reference.wav";b=root/"copy.wav";fixture(a)
            subprocess.run(["ffmpeg","-v","error","-i",str(a),"-c","copy",str(b)],check=True)
            r=compare(a,b)
            self.assertTrue(r["same_pcm"])
            self.assertFalse(r["same_cues"])
            self.assertEqual(r["missing_ids"],["1","2"])
            chapters=[json.loads(subprocess.check_output(["ffprobe","-v","error","-show_chapters","-of","json",str(f)]))["chapters"] for f in (a,b)]
            self.assertEqual([(c["start"],c["tags"]["title"]) for c in chapters[0]],[(1000,"Intro"),(2000,"Cut")])
            self.assertEqual(chapters[1],[])
            proc=subprocess.run([sys.executable,"wave_cue_receipt.py",str(a),str(b)],capture_output=True)
            self.assertEqual(proc.returncode,1,proc.stderr)
            self.assertEqual(json.loads(proc.stdout),r)


if __name__=="__main__":
    unittest.main()
