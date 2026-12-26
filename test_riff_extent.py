"""Native WAV chunk ambiguity regression on invented nonmusical PCM."""
import shutil
import struct
import subprocess
import tempfile
from pathlib import Path
import unittest
import wave
from onset import read_wav, audit


def chunk(kind, body):
    return kind + struct.pack("<I", len(body)) + body + (b"\0" if len(body) % 2 else b"")


def riff(*chunks):
    body = b"WAVE" + b"".join(chunks)
    return b"RIFF" + struct.pack("<I", len(body)) + body


FMT = chunk(b"fmt ", struct.pack("<HHIIHH", 1, 1, 48000, 96000, 2, 16))
QUIET = chunk(b"data", struct.pack("<4h", *([0] * 4)))
LOUD = chunk(b"data", struct.pack("<4h", *([24000] * 4)))


class RiffExtentTests(unittest.TestCase):
    def test_reject_ambiguous_or_inconsistent_layout_allow_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "case.wav"
            for data in (riff(FMT, QUIET), riff(FMT, chunk(b"JUNK", b"x"), QUIET, chunk(b"JUNK", b"abc"))):
                p.write_bytes(data)
                self.assertEqual(read_wav(p), (48000, [0]*4))
            bad_fmt = chunk(b"fmt ", struct.pack("<HHIIHH", 1, 1, 48000, 48000, 1, 16))
            for data in (riff(FMT, QUIET, LOUD), riff(FMT, LOUD, QUIET),
                         riff(FMT, QUIET) + LOUD, riff(FMT, QUIET, FMT),
                         riff(bad_fmt, QUIET), riff(FMT, QUIET)[:-1],
                         riff(FMT, chunk(b"data", b"abc")), riff(FMT)):
                p.write_bytes(data)
                with self.assertRaises(ValueError):
                    read_wav(p)
                self.assertEqual(p.read_bytes(), data)

    @unittest.skipUnless(shutil.which("ffmpeg"), "optional native FFmpeg replay")
    def test_native_reader_disagreement_at_same_declared_origin(self):
        version = subprocess.check_output(["ffmpeg", "-version"], text=True).splitlines()[0]
        if "7.1.6" not in version:
            self.skipTest("native duplicate data behavior calibrated on FFmpeg 7.1.6")
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "case.wav"
            for data, python_samples, ffmpeg_samples in (
                (riff(FMT, QUIET), [0]*4, [0]*4),
                (riff(FMT, QUIET, LOUD), [0]*4, [24000]*4),
                (riff(FMT, LOUD, QUIET), [24000]*4, [0]*4),
                (riff(FMT, QUIET)+LOUD, [0]*4, [24000]*4),
            ):
                p.write_bytes(data)
                with wave.open(str(p), "rb") as native:
                    pcm = native.readframes(native.getnframes())
                py = [x[0] for x in struct.iter_unpack("<h", pcm)]
                decoded = subprocess.check_output(["ffmpeg", "-v", "error", "-nostdin", "-i", str(p),
                                                   "-f", "s16le", "pipe:1"])
                ff = [x[0] for x in struct.iter_unpack("<h", decoded)]
                self.assertEqual(py, python_samples)
                self.assertEqual(ff, ffmpeg_samples)
                if py != ff:
                    self.assertNotEqual(audit(py, 4, 0, 0, "1/10")["classification"],
                                        audit(ff, 4, 0, 0, "1/10")["classification"])
                    with self.assertRaises(ValueError):
                        read_wav(p)
                else:
                    self.assertEqual(read_wav(p), (48000, python_samples))
