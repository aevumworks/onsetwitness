import hashlib,json,shutil,struct,subprocess,sys,tempfile,unittest,wave
from pathlib import Path
from peak_policy_review import review

class PeakPolicy(unittest.TestCase):
    def test_near_boundary_and_distinct_gates(self):
        m={'sample_peak':16000,'filter_reported_peak_dbtp':-1.0,'pcm_sha256':'a'*64,'sample_rate':48000,'frames':48000,'channels':1}
        self.assertIsNone(review(m,'-1')['matches'])
        self.assertTrue(review({**m,'filter_reported_peak_dbtp':-1.02},'-1')['matches'])
        self.assertFalse(review({**m,'filter_reported_peak_dbtp':-0.98},'-1')['matches'])
        self.assertFalse(review({**m,'sample_peak':32768},'-1')['matches'])
        with self.assertRaises(ValueError):review(m,'NaN')
    @unittest.skipUnless(shutil.which('ffmpeg'),'native FFmpeg required')
    def test_native_equal_sample_peaks_different_filter_peaks(self):
        from replay_peak_policy import run
        r=run()
        self.assertEqual(r['sample_only_passes'],12)
        # Native oversampling measurements can vary slightly by build.
        self.assertEqual(r['paired_policy_passes'],7)
        self.assertTrue(all(r['cases'][i]['sample_peak']==r['cases'][i+1]['sample_peak']==r['cases'][i+2]['sample_peak'] for i in range(0,12,3)))
        with tempfile.TemporaryDirectory(prefix='音频 test ') as td:
            p=Path(td)/'input.wav'
            with wave.open(str(p),'wb') as w:w.setparams((1,2,48000,192000,'NONE','not compressed'));w.writeframes(struct.pack('<4h',28000,28000,-28000,-28000)*48000)
            pin=hashlib.sha256(p.read_bytes()).hexdigest()
            args=[sys.executable,'-S','-B','peak_policy_review.py',str(p),'--max-db','-1','--mono-as','single']
            x=subprocess.run(args,capture_output=True);self.assertEqual(x.returncode,1,x.stderr)
            self.assertEqual(json.loads(x.stdout)['sample_policy'],'pass')
            self.assertEqual(hashlib.sha256(p.read_bytes()).hexdigest(),pin)
if __name__=='__main__':unittest.main()
