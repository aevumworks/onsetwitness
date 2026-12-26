import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import wave

from loudness_projection import measure
from replay_loudness_projection import fixtures,replay,RATE


class LoudnessProjectionTests(unittest.TestCase):
    def test_reject_bad_scope_without_running_ffmpeg(self):
        for args in ((b"\0",RATE,1,"single"),(b"\0"*8,1,1,"single"),
                     (b"\0"*8,RATE,3,"single"),(b"\0"*8,RATE,1,"guess")):
            with self.assertRaises(ValueError):measure(*args)

    @unittest.skipUnless(shutil.which("ffmpeg"),"optional native FFmpeg")
    def test_native_dual_mono_and_duplicated_stereo(self):
        rows=replay()
        a,b,c=(rows[k] for k in ("mono_single","mono_dual","stereo_duplicated"))
        self.assertTrue(rows["per_channel_pcm_matches"])
        self.assertEqual(a["pcm_sha256"],b["pcm_sha256"])
        self.assertEqual({r["frames"] for r in (a,b,c)},{192000})
        self.assertEqual({r["sample_peak"] for r in (a,b,c)},{6000})
        self.assertAlmostEqual(b["integrated_lufs"]-a["integrated_lufs"],3.0,delta=.1)
        self.assertAlmostEqual(c["integrated_lufs"],b["integrated_lufs"],delta=.1)
        self.assertAlmostEqual(c["filter_reported_peak_dbtp"],a["filter_reported_peak_dbtp"],delta=.1)
        with self.assertRaises(ValueError):measure(bytes(RATE*2),RATE,1,"single")
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"音频 sample.wav"
            raw,_=fixtures()
            with wave.open(str(path),"wb") as f:
                f.setparams((1,2,RATE,0,"NONE","not compressed"));f.writeframes(raw)
            before=path.read_bytes()
            proc=subprocess.run([sys.executable,"-B","loudness_projection.py",str(path),
                                 "--mono-as","dual"],capture_output=True)
            self.assertEqual(proc.returncode,0,proc.stderr)
            self.assertEqual(json.loads(proc.stdout),b)
            self.assertEqual(path.read_bytes(),before)


if __name__=="__main__":unittest.main()
