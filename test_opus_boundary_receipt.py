import shutil
import struct
import unittest
from opus_boundary_receipt import ogg_crc, pages, header
from replay_opus_boundary import replay

def page(payload, flags, gp, seq=0, serial=7):
    raw=bytearray(b"OggS\0"+bytes([flags])+struct.pack("<QII",gp,serial,seq)+b"\0"*4+bytes([1,len(payload)])+payload)
    struct.pack_into("<I",raw,22,ogg_crc(raw))
    return bytes(raw)

class OpusBoundaryTests(unittest.TestCase):
    def test_crc_and_supported_header(self):
        head=b"OpusHead\x01\x01"+struct.pack("<HIhB",312,48000,0,0)
        good=page(head,2,0)+page(b"data",4,48312,1)
        self.assertEqual(header(good),{"channels":1,"pre_skip":312,"final_granule":48312,"declared_samples":48000})
        for bad in (good[:-1],good[:-1]+b"x",good+good,page(head,2,0),page(head,2,0)+page(b"data",4,311,1),
                    page(head,2,0)+page(b"data",4,48312,1,serial=8)):
            with self.subTest(bad=bad[-20:]),self.assertRaises(ValueError):
                header(bad)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"native FFmpeg required")
    def test_actual_native_boundaries(self):
        r=replay()
        self.assertTrue(r["approved_unchanged"])
        self.assertEqual(r["reference"]["decoded_samples"],48000)
        cases=r["cases"]
        self.assertEqual([cases[k]["decoded_samples"] for k in cases],[48000,47520,47760,48000])
        self.assertTrue(all(v["packet_payloads_match"] and v["expected_common_interval_matches"] for v in cases.values()))
        self.assertTrue(cases["copy"]["pcm_matches"])
        self.assertTrue(cases["same_length_shift"]["same_sample_count"])
        self.assertFalse(cases["same_length_shift"]["pcm_matches"])
