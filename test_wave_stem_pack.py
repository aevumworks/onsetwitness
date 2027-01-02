import io
import json
import struct
import tempfile
import unittest
import wave
import zipfile
from pathlib import Path
from wave_stem_pack import contract,digest,manifest,verify,produce

def mono(samples):
    b=io.BytesIO()
    with wave.open(b,"wb") as f:
        f.setparams((1,2,48000,0,"NONE","not compressed"));f.writeframes(samples)
    return b.getvalue()

def source(samples):
    from wave_channel_roster import PCM_GUID
    frames=len(samples[0])//2
    fmt=struct.pack("<HHIIHHHHI16s",65534,2,48000,192000,4,16,22,16,3,PCM_GUID)
    data=b"".join(samples[0][i:i+2]+samples[1][i:i+2] for i in range(0,frames*2,2))
    body=b"WAVEfmt "+struct.pack("<I",len(fmt))+fmt+b"data"+struct.pack("<I",len(data))+data
    return b"RIFF"+struct.pack("<I",len(body))+body

def pack(entries):
    b=io.BytesIO()
    with zipfile.ZipFile(b,"w") as z:
        for n,v in entries:z.writestr(n,v)
    return b.getvalue()

class StemPackTests(unittest.TestCase):
    def setUp(self):
        self.samples=[struct.pack("<hh",1,-2),struct.pack("<hh",3,-4)]
        self.source=source(self.samples)
        self.plan={"source_sha256":digest(self.source),"roster":{"rate":48000,"frames":2,"roles":["FL","FR"],"role_sha256":dict(zip(["FL","FR"],map(digest,self.samples)))}}
        self.approval=json.dumps(self.plan).encode()
        self.entries=[("manifest.json",manifest(self.plan)),("FL.wav",mono(self.samples[0])),("FR.wav",mono(self.samples[1]))]
    def test_role_and_member_contract(self):
        self.assertTrue(verify(pack(self.entries),self.plan)["accepted"])
        for bad in [self.entries[:-1], self.entries+[("other.wav",self.entries[1][1])], [self.entries[0],("FL.wav",self.entries[2][1]),("FR.wav",self.entries[1][1])], [self.entries[0],("FL.wav",self.entries[1][1]+b"x"),self.entries[2]]]:
            with self.assertRaises(ValueError):verify(pack(bad),self.plan)
    def test_source_pin_and_no_overwrite(self):
        pin=digest(self.approval)
        self.assertEqual(contract(self.source,self.approval,pin),self.plan)
        for changed,approval,p in [(self.source+b"x",self.approval,pin),(self.source,self.approval+b" ",pin),(self.source,self.approval,"0"*64)]:
            with self.assertRaises(ValueError):contract(changed,approval,p)
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d);src=folder/"src.wav";ap=folder/"approve.json";out=folder/"out.zip"
            src.write_bytes(self.source);ap.write_bytes(self.approval);out.write_bytes(b"keep")
            with self.assertRaises(FileExistsError):produce(src,ap,pin,out,"nonexistent-ffmpeg")
            self.assertEqual(out.read_bytes(),b"keep")
