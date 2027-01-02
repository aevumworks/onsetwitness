import hashlib
import io
import json
from pathlib import Path
import struct
import tempfile
import unittest
import wave
from raw_pcm_wrap import wrap,main

class RawPCMTest(unittest.TestCase):
    def test_odd_unsigned_and_signed(self):
        expected=bytes([0,128,255])
        for encoding,raw in (("PCM_U8",expected),("PCM_S8",bytes([128,0,127]))):
            wav=wrap(raw,8000,1,encoding,"little")
            self.assertEqual(len(wav),48)
            self.assertEqual(struct.unpack("<I",wav[4:8])[0],len(wav)-8)
            self.assertEqual(struct.unpack("<I",wav[40:44])[0],3)
            self.assertEqual(wav[44:],expected+b"\0")
            with wave.open(io.BytesIO(wav)) as f:
                self.assertEqual(f.getnframes(),3)
                self.assertEqual(f.readframes(4),expected)

    def test_big_endian_exact_no_channel_reorder(self):
        for width in (2,3,4):
            raw=bytes(range(width*4))
            wav=wrap(raw,48000,2,f"PCM_{width*8}","big")
            expected=b"".join(raw[i:i+width][::-1] for i in range(0,len(raw),width))
            with wave.open(io.BytesIO(wav)) as f:
                self.assertEqual(f.getnframes(),2)
                self.assertEqual(f.readframes(2),expected)

    def test_refuse_partial_or_unknown(self):
        for raw,rate,channels,encoding,endian in ((b"x",8000,2,"PCM_U8","little"),(b"xyz",8000,1,"PCM_16","big"),(b"x",0,1,"PCM_U8","little"),(b"x",8000,1,"float","little"),(b"x",8000,1,"PCM_U8","native")):
            with self.assertRaises(ValueError):
                wrap(raw,rate,channels,encoding,endian)

    def test_cli_preserves_files(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);source=root/"raw";plan=root/"plan";out=root/"out"
            raw=b"\x00\x80\xff";source.write_bytes(raw)
            good={"rate":8000,"channels":1,"encoding":"PCM_U8","endian":"little","source_sha256":hashlib.sha256(raw).hexdigest()}
            bad={**good,"source_sha256":"0"*64}
            for record,status in ((bad,2),(good,0),(good,2)):
                data=json.dumps(record).encode();plan.write_bytes(data)
                args=[str(source),str(plan),str(out),"--plan-sha256",hashlib.sha256(data).hexdigest()]
                self.assertEqual(main(args),status)
                self.assertEqual(source.read_bytes(),raw)
                if record==bad:
                    self.assertFalse(out.exists())
            self.assertEqual(out.read_bytes(),wrap(raw,8000,1,"PCM_U8","little"))
