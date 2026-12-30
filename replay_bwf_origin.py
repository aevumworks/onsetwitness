"""Real FFmpeg PCM copies of diagnostic audio: first-sample origin is separate."""
import hashlib,json,struct,subprocess,tempfile,wave
from pathlib import Path
from wave_bwf_origin_receipt import compare,inspect

def run():
    rows=[]
    with tempfile.TemporaryDirectory(prefix="BWF origin ") as td:
        d=Path(td)
        for n,(rate,origin) in enumerate(((48000,0),(48000,1234567),(96000,4294967305))):
            p=d/f"src-{n}.wav";a=d/f"bwf-{n}.wav"
            with wave.open(str(p),"wb") as w:
                w.setparams((1,2,rate,0,"NONE","not compressed"))
                w.writeframes(struct.pack("<1000h",*range(1000)))
            def copy(inp,out,options):
                subprocess.run(["ffmpeg","-v","error","-i",str(inp),"-c:a","copy",*options,str(out)],check=True,capture_output=True)
            copy(p,a,["-metadata",f"time_reference={origin}","-write_bext","1"])
            raw=a.read_bytes();pin=hashlib.sha256(raw).hexdigest()
            assert inspect(raw)["time_reference_samples"]==origin
            for mode,options in (("default",[]),("preserve",["-write_bext","1"]),("shift",["-metadata",f"time_reference={origin+1}","-write_bext","1"])):
                b=d/f"{n}-{mode}.wav";copy(a,b,options);r=compare(raw,b.read_bytes(),pin)
                # Separate stdlib WAV decoder and known fixture integer provide
                # independent PCM and expected-timestamp controls.
                with wave.open(str(a),"rb") as x,wave.open(str(b),"rb") as y:
                    equal=(x.getparams()[:4]==y.getparams()[:4] and x.readframes(x.getnframes())==y.readframes(y.getnframes()))
                rows.append({"rate":rate,"origin":origin,"route":mode,"pcm_equal_independent":equal,"delivered_origin":r["delivered"]["time_reference_samples"],"matched":r["matches"]})
            assert a.read_bytes()==raw
    return {"cases":rows}
if __name__=="__main__":print(json.dumps(run(),sort_keys=True,indent=2))
