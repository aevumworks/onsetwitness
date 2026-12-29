import hashlib,json
from pathlib import Path
import shutil,struct,subprocess,tempfile,unittest,wave
from mp3_join_receipt import compare,observe,validate_plan


class MP3JoinTests(unittest.TestCase):
    def test_contract_bounds_and_relative_paths(self):
        good={"schema":"onsetwitness.mp3-join.v1","segments":[{"path":"clips/one.mp3","sha256":"a"*64}]}
        self.assertEqual(validate_plan(good),good["segments"])
        for p in ("../a.mp3","/a.mp3","C:/a.mp3","./a.mp3","a\\b"):
            with self.assertRaises(ValueError):
                validate_plan(dict(good,segments=[{"path":p,"sha256":"a"*64}]))

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"native FFmpeg")
    def test_actual_concat_preserves_packet_roster_but_extends_pcm(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            def ff(*args):
                return subprocess.check_output(["ffmpeg","-v","error","-nostdin",*map(str,args)],timeout=30)
            counts=(2400,3600,4800);rows=[]
            for i,n in enumerate(counts):
                src=root/f"clip{i}.wav";dest=root/f"clip{i}.mp3"
                a=[0]*n
                for k in range(200,260):
                    a[k]=20000 if k%2==0 else -20000
                with wave.open(str(src),"wb") as w:
                    w.setparams((1,2,24000,n,"NONE","not compressed"));w.writeframes(struct.pack("<"+"h"*n,*a))
                ff("-i",src,"-c:a","libmp3lame","-b:a","64k",dest)
                rows.append({"path":dest.name,"sha256":hashlib.sha256(dest.read_bytes()).hexdigest()})
            contract={"schema":"onsetwitness.mp3-join.v1","segments":rows}
            concat=root/"concat.txt"
            concat.write_text("".join(f"file clip{i}.mp3\n" for i in range(3)),encoding="utf-8")
            joined=root/"joined.mp3"
            ff("-f","concat","-safe",1,"-i",concat,"-c","copy",joined)
            result=compare(root,contract,joined)
            self.assertEqual(result["approved_segment_frames"],list(counts))
            self.assertTrue(result["packet_payloads_match"])
            self.assertFalse(result["matched"])
            self.assertFalse(result["decoded_pcm_matches"])
            self.assertGreater(result["frame_delta"],0)
            baseline=b"".join(observe(root/row["path"])[3] for row in rows)
            actual=observe(joined)[3]
            self.assertEqual(len(baseline)//2,sum(counts))
            self.assertEqual(len(actual)//2,result["delivered_frames"])
            def marker_starts(pcm):
                frames=struct.unpack("<"+"h"*(len(pcm)//2),pcm)
                starts=[];last=-100
                for i,value in enumerate(frames):
                    if abs(value)>5000:
                        if i-last>64:starts.append(i)
                        last=i
                return starts
            approved_markers,delivery_markers=marker_starts(baseline),marker_starts(actual)
            self.assertEqual(len(approved_markers),3);self.assertEqual(len(delivery_markers),3)
            shifts=[b-a for a,b in zip(approved_markers,delivery_markers)]
            self.assertEqual(shifts[0],0)
            self.assertGreater(shifts[1],0);self.assertGreater(shifts[2],shifts[1])
            # Positive control: exactly one independently decoded segment.
            self.assertTrue(compare(root,dict(contract,segments=rows[:1]),root/"clip0.mp3")["matched"])
            self.assertEqual(rows,[{"path":row["path"],"sha256":hashlib.sha256((root/row["path"]).read_bytes()).hexdigest()} for row in rows])

if __name__=="__main__":unittest.main()
