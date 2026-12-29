import hashlib,json,os
from pathlib import Path
import shutil,struct,subprocess,sys,tempfile,unittest,wave
from unittest.mock import patch
from mp3_join_to_wav import compile_wav,publish_pcm
from mp3_join_receipt import observe


class MP3PCMTests(unittest.TestCase):
    def test_no_overwrite_even_on_publication_race(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);out=root/"new.wav";pcm=struct.pack("<hh",12,-4)
            # Ordinary exclusive publication first.
            result=publish_pcm(out,24000,1,pcm)
            self.assertEqual(result["frames"],2)
            before=out.read_bytes()
            with self.assertRaises(FileExistsError):
                publish_pcm(out,24000,1,pcm)
            self.assertEqual(out.read_bytes(),before)
            target=root/"race.wav";original_link=os.link
            def race(src,dst):
                Path(dst).write_bytes(b"independent race")
                original_link(src,dst)
            with patch("mp3_join_to_wav.os.link",side_effect=race):
                with self.assertRaises(FileExistsError):
                    publish_pcm(target,24000,1,pcm)
            self.assertEqual(target.read_bytes(),b"independent race")
            self.assertFalse(list(root.glob(".mp3-join-*")))
            with self.assertRaises(ValueError):
                publish_pcm(root/"bad.wav",24000,1,b"odd")
            self.assertFalse((root/"bad.wav").exists())

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"native FFmpeg")
    def test_native_independent_decode_reconstructs_exact_timeline(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);rows=[]
            counts=(2400,3600,4800)
            def ff(*args):
                return subprocess.check_output(["ffmpeg","-v","error","-nostdin",*map(str,args)],timeout=30)
            for i,n in enumerate(counts):
                source=root/f"c{i}.wav";dest=root/f"c{i}.mp3"
                a=[0]*n
                for k in range(200,260):a[k]=20000 if k%2==0 else -20000
                with wave.open(str(source),"wb") as w:
                    w.setparams((1,2,24000,n,"NONE","not compressed"));w.writeframes(struct.pack("<"+"h"*n,*a))
                ff("-i",source,"-c:a","libmp3lame","-b:a","64k",dest)
                rows.append({"path":dest.name,"sha256":hashlib.sha256(dest.read_bytes()).hexdigest()})
            baseline=b"".join(observe(root/r["path"])[3] for r in rows)
            plan={"schema":"onsetwitness.mp3-join.v1","segments":rows}
            contract=root/"approved.json";contract.write_text(json.dumps(plan),encoding="utf-8")
            pin=hashlib.sha256(contract.read_bytes()).hexdigest();out=root/"final.wav"
            args=[sys.executable,"-B","mp3_join_to_wav.py",str(root),str(contract),
                  "--out",str(out),"--require-contract-sha256",pin]
            r=subprocess.run(args,capture_output=True,text=True)
            self.assertEqual(r.returncode,0,r.stderr)
            receipt=json.loads(r.stdout);self.assertEqual(receipt["frames"],10800)
            self.assertEqual(receipt["segment_intervals"],[
                {"ordinal":0,"start_frame":0,"end_frame_exclusive":2400},
                {"ordinal":1,"start_frame":2400,"end_frame_exclusive":6000},
                {"ordinal":2,"start_frame":6000,"end_frame_exclusive":10800}])
            self.assertEqual(receipt["pcm_sha256"],hashlib.sha256(baseline).hexdigest())
            self.assertEqual(ff("-i",out,"-f","s16le","-"),baseline)
            delivered=out.read_bytes()
            self.assertEqual(subprocess.run(args,capture_output=True).returncode,2)
            self.assertEqual(out.read_bytes(),delivered)
            self.assertEqual(rows,[{"path":r["path"],"sha256":hashlib.sha256((root/r["path"]).read_bytes()).hexdigest()} for r in rows])
            self.assertFalse(list(root.glob(".mp3-join-*")))

if __name__=="__main__":unittest.main()
