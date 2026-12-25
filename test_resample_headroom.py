import json
from pathlib import Path
import shutil
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
import wave

from resample_headroom import check


@unittest.skipUnless(shutil.which('ffmpeg'),'requires FFmpeg')
class ResampleHeadroomTests(unittest.TestCase):
    def test_actual_cli_float_peak_and_source_unchanged(self):
        with TemporaryDirectory() as td:
            root=Path(td);cli=[sys.executable,str(Path(__file__).with_name('resample_headroom.py'))]
            for amp,code in ((0,0),(13000,0),(26214,1)):
                path=root/f'测试 {amp}.wav';data=[amp,amp,-amp,-amp]*12000
                with wave.open(str(path),'wb') as out:
                    out.setnchannels(1);out.setsampwidth(2);out.setframerate(48000)
                    out.writeframes(struct.pack(f'<{len(data)}h',*data))
                before=path.read_bytes();r=subprocess.run(cli+[str(path)],capture_output=True,text=True)
                self.assertEqual(r.returncode,code,r.stderr);result=json.loads(r.stdout)
                self.assertEqual(result['source_peak'],amp/32768)
                self.assertEqual(result['source_samples_at_integer_rails'],0)
                self.assertEqual(result['resampled_samples'],192000)
                if code:self.assertGreater(result['resampled_float_peak'],1);self.assertGreater(result['resampled_samples_above_one'],0)
                else:self.assertEqual(result['resampled_samples_above_one'],0)
                if amp==0:self.assertIsNone(result['resampled_peak_dbfs'])
                self.assertEqual(path.read_bytes(),before)
            stereo=root/'stereo.wav'
            with wave.open(str(stereo),'wb') as out:
                out.setnchannels(2);out.setsampwidth(2);out.setframerate(48000);out.writeframes(b'\0'*100)
            with self.assertRaises(ValueError):check(stereo)
            r=subprocess.run(cli+[str(stereo)],capture_output=True,text=True)
            self.assertEqual(r.returncode,2,r.stderr)
