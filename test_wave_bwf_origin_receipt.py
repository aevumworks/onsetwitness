import hashlib,shutil,struct,subprocess,sys,tempfile,unittest,json
from pathlib import Path
from wave_bwf_origin_receipt import compare,inspect

def riff(origin,rate=48000,duplicate=False,short=False):
    def chunk(name,b):return name+struct.pack("<I",len(b))+b+b"\0"*(len(b)%2)
    fmt=chunk(b"fmt ",struct.pack("<HHIIHH",1,1,rate,rate*2,2,16))
    data=chunk(b"data",struct.pack("<3h",-20,0,20))
    ext=b""
    if origin is not None:
        b=bytearray(601 if short else 602);struct.pack_into("<QH",b,338,origin,1)
        ext=chunk(b"bext",b)
        if duplicate:ext+=ext
    body=b"WAVE"+fmt+ext+data
    return b"RIFF"+struct.pack("<I",len(body))+body

class BWFOriginTests(unittest.TestCase):
    def test_zero_presence_high_word_and_cli(self):
        for origin in (0,1,2**32+7,2**64-1):
            raw=riff(origin,96000);self.assertEqual(inspect(raw)["time_reference_samples"],origin)
        a=riff(0);pin=hashlib.sha256(a).hexdigest()
        self.assertTrue(compare(a,a,pin)["matches"])
        self.assertFalse(compare(a,riff(None),pin)["same_origin"])
        self.assertFalse(compare(a,riff(0,96000),pin)["same_origin"])
        for bad in (riff(1,duplicate=True),riff(0,short=True)):
            with self.assertRaises(ValueError):inspect(bad)
        with self.assertRaises(ValueError):compare(a,a,"0"*64)
        with tempfile.TemporaryDirectory(prefix="音频 origin ") as d:
            x,y=Path(d)/"approved.wav",Path(d)/"delivered.wav";x.write_bytes(a)
            cmd=[sys.executable,"-S","-B","wave_bwf_origin_receipt.py",str(x),str(y),"--require-approved-sha256",pin]
            for b,code in ((a,0),(riff(None),1),(riff(2),1),(riff(2,short=True),2)):
                y.write_bytes(b);p=subprocess.run(cmd,capture_output=True)
                self.assertEqual(p.returncode,code,p.stderr)
                if code!=2:self.assertEqual(json.loads(p.stdout),compare(a,b,pin))
            self.assertEqual(x.read_bytes(),a)

    @unittest.skipUnless(shutil.which("ffmpeg"),"native FFmpeg required")
    def test_native_copy_origin_independent_of_pcm(self):
        from replay_bwf_origin import run
        r=run()["cases"]
        self.assertEqual(len(r),9)
        self.assertTrue(all(x["pcm_equal_independent"] for x in r))
        self.assertEqual([x["matched"] for x in r],[False,True,False]*3)
        self.assertEqual([x["delivered_origin"] for x in r],[None,0,1,None,1234567,1234568,None,4294967305,4294967306])
if __name__=="__main__":unittest.main()
