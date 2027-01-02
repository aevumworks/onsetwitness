import hashlib
import json
from pathlib import Path
import struct
import unittest
from wave_channel_roster import decode,review,PCM_GUID
def fixture(mask=0x33,swap=False):
    samples=[[i+10*j for j in range(4)] for i in range(3)]
    want=dict(rate=48000,frames=3,roles=["FL","FR","BL","BR"],
              role_sha256={r:hashlib.sha256(b"".join(struct.pack("<h",x[j]) for x in samples)).hexdigest()
                           for j,r in enumerate(["FL","FR","BL","BR"])})
    fmt=struct.pack("<HHIIHHHHI16s",65534,4,48000,384000,8,16,22,16,mask,PCM_GUID)
    data=b"".join(struct.pack("<4h",*( [x[1],x[0],x[2],x[3]] if swap else x)) for x in samples)
    chunks=b"fmt "+struct.pack("<I",len(fmt))+fmt+b"data"+struct.pack("<I",len(data))+data
    raw=b"RIFF"+struct.pack("<I",4+len(chunks))+b"WAVE"+chunks
    return raw,want
class ChannelRosterTest(unittest.TestCase):
    def test_role_and_samples(self):
        raw,want=fixture()
        self.assertTrue(review(raw,want)["accepted"])
        _,data=decode(raw)
        alt,_=fixture(mask=0x603)
        self.assertEqual(decode(alt)[1],data)
        r=review(alt,want)
        self.assertEqual(r["missing"],["BL","BR"]);self.assertEqual(r["extra"],["SL","SR"])
        wrong,_=fixture(swap=True)
        self.assertEqual(review(wrong,want)["changed"],["FL","FR"])
    def test_refuse_bad_masks_and_extent(self):
        for mask in (0,0x3,0x80000033):
            with self.assertRaises(ValueError):decode(fixture(mask)[0])
        raw,_=fixture()
        with self.assertRaises(ValueError):decode(raw[:-1])
        body=raw[12:]+raw[12:]
        with self.assertRaises(ValueError):decode(b"RIFF"+struct.pack("<I",len(body)+4)+b"WAVE"+body)
    def test_native_records(self):
        for v in ("716","702"):
            rows=json.loads((Path(__file__).resolve().parent/f"wave-channel-{v}-observed.json").read_text())["cases"]
            self.assertEqual(len(rows),18)
            self.assertEqual(sum(r["receipt"]["accepted"] for r in rows),6)
            self.assertTrue(all(r["same_pcm_bytes"] for r in rows if r["case"]=="relabeled"))
            self.assertTrue(all(r["same_unordered_channel_hashes"] for r in rows))
