import hashlib,json,struct,subprocess,sys,tempfile,unittest,wave
from pathlib import Path
from audio_track_receipt import review,RATE
class AudioTrackTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.d=Path(self.tmp.name);self.src=self.d/'原始 clip.mov';self.src.write_bytes(b'synthetic receipt source');self.wav=self.d/'实际 audio.wav';self.raw=struct.pack('<4h',1,2,3,4)
        self.plan={'source_sha256':hashlib.sha256(self.src.read_bytes()).hexdigest(),'audio_ordinal':1,'sample_rate':RATE,'frames':4,'pcm_sha256':hashlib.sha256(self.raw).hexdigest()}
    def tearDown(self):self.tmp.cleanup()
    def output(self,raw=None,rate=RATE):
        with wave.open(str(self.wav),'wb') as w:w.setnchannels(1);w.setsampwidth(2);w.setframerate(rate);w.writeframes(self.raw if raw is None else raw)
    def test_selected_pcm_and_same_count_wrong_samples(self):
        self.output();self.assertTrue(review(self.src,self.plan,self.wav)['matched'])
        self.output(struct.pack('<4h',4,3,2,1));r=review(self.src,self.plan,self.wav);self.assertTrue(r['frames_match']);self.assertFalse(r['pcm_matches']);self.assertFalse(r['matched'])
        self.output(rate=44100);self.assertFalse(review(self.src,self.plan,self.wav)['sample_rate_matches'])
    def test_stale_source_pin_and_invalid_plan(self):
        self.output();self.src.write_bytes(b'changed')
        with self.assertRaises(ValueError):review(self.src,self.plan,self.wav)
        with self.assertRaises(ValueError):review(self.src,{**self.plan,'audio_ordinal':True},self.wav)
    def test_cli_plan_pin_and_read_only_inputs(self):
        self.output();p=self.d/'plan.json';p.write_text(json.dumps(self.plan),encoding='utf8');pin=hashlib.sha256(p.read_bytes()).hexdigest()
        for raw,h,code in ((self.raw,pin,0),(struct.pack('<4h',4,3,2,1),pin,1),(self.raw,'0'*64,2)):
            self.output(raw);before=(self.src.read_bytes(),p.read_bytes(),self.wav.read_bytes());r=subprocess.run([sys.executable,'-S','-B','audio_track_receipt.py','verify',str(self.src),str(p),str(self.wav),'--plan-sha256',h],capture_output=True);self.assertEqual(r.returncode,code,r.stderr);self.assertEqual(before,(self.src.read_bytes(),p.read_bytes(),self.wav.read_bytes()))
