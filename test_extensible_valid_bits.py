"""Reject unsupported valid-bit declarations before mono full-width PCM16 auditing."""
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import wave
from pathlib import Path

from onset import read_wav
from test_riff_extent import chunk,riff
from test_wave_role_review import extended

PCM=[0,7,-7,16]


class ExtensibleValidBitsTest(unittest.TestCase):
    def test_full_valid_bits_only(self):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/"fixture.wav"
            for valid,samples in ((16,PCM),(12,PCM),(12,[0,0,0,16]),(0,PCM),(17,PCM)):
                raw=riff(extended(4,valid=valid),chunk(b"data",struct.pack("<4h",*samples)))
                path.write_bytes(raw)
                if valid!=16:
                    with self.assertRaises(ValueError):read_wav(path)
                elif sys.version_info >= (3,12):
                    self.assertEqual(read_wav(path),(48000,samples))
                self.assertEqual(path.read_bytes(),raw)
            # Replace the PCM subtype GUID, verify refusal before native decoding.
            bad=bytearray(extended(4,valid=16));bad[-16]=3
            path.write_bytes(riff(bytes(bad),chunk(b"data",struct.pack("<4h",*PCM))))
            with self.assertRaises(ValueError):read_wav(path)

    @unittest.skipUnless(shutil.which("ffmpeg") and sys.version_info>=(3,12),"optional native decoders")
    def test_native_decoders_can_disagree_on_unsupported_width(self):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/"fixture.wav"
            observations={}
            for valid in (16,12,0,17):
                raw=riff(extended(4,valid=valid),chunk(b"data",struct.pack("<4h",*PCM)))
                path.write_bytes(raw)
                with wave.open(str(path),"rb") as stream:
                    self.assertEqual(stream.getsampwidth(),2)
                    self.assertEqual(list(struct.unpack("<4h",stream.readframes(4))),PCM)
                proc=subprocess.run(["ffmpeg","-v","error","-nostdin","-i",str(path),"-f","s16le","pipe:1"],
                                    capture_output=True,timeout=20)
                decoded=[x for (x,) in struct.iter_unpack("<h",proc.stdout)]
                observations[valid]=(proc.returncode,decoded,bool(proc.stderr.strip()))
                self.assertEqual(path.read_bytes(),raw)
            self.assertEqual(observations[16],(0,PCM,False))
            # 12 valid bits and malformed 0/17 must never reach the strict
            # PCM16 audit even if a general-purpose native decoder accepts them.
            # Record installed decoder behavior without assuming other versions.
            print("native extensible valid-bit observations",observations)


if __name__=="__main__":unittest.main()
