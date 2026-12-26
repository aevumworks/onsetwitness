"""Synthetic nonmusical PCM samples; compare native named-channel routing."""
import json
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest

from onset import read_wav, audit
from test_riff_extent import chunk, riff, FMT
from wave_role_review import declared_role, PCM_GUID

PCM = [0, 16000, -16000, 0]
DATA = chunk(b'data', struct.pack('<4h', *PCM))


def extended(mask, valid=16, extra=22):
    return chunk(b'fmt ', struct.pack('<HHIIHHHHI', 65534, 1, 48000, 96000,
                                     2, 16, extra, valid, mask) + PCM_GUID)


class WaveRoleReview(unittest.TestCase):
    def test_independent_role_contract(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / 'sample.wav'
            for fmt, role in [(FMT, 'unspecified'), (extended(0), 'unspecified'),
                              (extended(1), 'FL'), (extended(2), 'FR'),
                              (extended(4), 'FC'), (extended(8), 'LFE')]:
                raw = riff(fmt, DATA)
                p.write_bytes(raw)
                self.assertEqual(declared_role(p), role)
                for expected in (role, 'FL' if role != 'FL' else 'FR'):
                    run = subprocess.run([sys.executable, 'wave_role_review.py', str(p),
                                          '--expected-role', expected], capture_output=True, text=True)
                    self.assertEqual(run.returncode, int(expected != role), run.stderr)
                    self.assertEqual(json.loads(run.stdout)['declared_role'], role)
                self.assertEqual(p.read_bytes(), raw)
            for fmt in (extended(3), extended(1, valid=8), extended(1, extra=24)):
                p.write_bytes(riff(fmt, DATA))
                with self.assertRaises(ValueError):
                    declared_role(p)

    @unittest.skipUnless(shutil.which('ffmpeg') and sys.version_info >= (3, 12),
                         'native FFmpeg and Python extensible WAV replay')
    def test_native_named_channel_routing(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / 'sample.wav'
            for mask, left, right in [(1, PCM, [0]*4), (2, [0]*4, PCM),
                                      (4, PCM, PCM), (8, [0]*4, [0]*4)]:
                raw = riff(extended(mask), DATA)
                p.write_bytes(raw)
                self.assertEqual(read_wav(p), (48000, PCM))
                self.assertEqual(audit(PCM, 4, 0, 0, '1/10')['classification'], 'all_at_or_above')
                result = subprocess.check_output(['ffmpeg', '-v', 'error', '-nostdin', '-i', str(p),
                                                  '-af', 'pan=stereo|FL=FL+FC|FR=FR+FC',
                                                  '-f', 's16le', 'pipe:1'])
                self.assertEqual(list(struct.iter_unpack('<hh', result)), list(zip(left, right)))
                self.assertEqual(p.read_bytes(), raw)
