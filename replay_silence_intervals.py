"""Native FFmpeg packetization evidence: original synthetic PCM, no music."""
import json,re,struct,subprocess,wave
from pathlib import Path
from tempfile import TemporaryDirectory
from silence_interval_receipt import frame_from_seconds,review,zero_runs
RATE=8000
MIN=40
SIZES=(16,80,160,320,800,1024)
LOG=re.compile(r'^\[silencedetect [^]]+\] silence_(start|end): ([0-9.]+)')
META=re.compile(r'^\[Parsed_ametadata_[^]]+\] lavfi\.silence_(start|end)=([0-9.]+)')

def run():
    rows=[]
    with TemporaryDirectory(prefix="silence-calibration-") as td:
        p=Path(td)/"cal.wav"
        for tail in (False,True):
            samples=[0 if (i//80)%2==0 else 1000 for i in range(800+80*tail)]
            expected=zero_runs(samples,MIN)
            with wave.open(str(p),"wb") as w:
                w.setparams((1,2,RATE,0,"NONE","not compressed"))
                w.writeframes(struct.pack("<"+"h"*len(samples),*samples))
            for size in SIZES:
                args=["ffmpeg","-hide_banner","-nostats","-i",str(p),"-af",
                      f"asetnsamples=n={size}:p=0,silencedetect=n=0.001:d=0.005,ametadata=mode=print","-f","null","-"]
                result=subprocess.run(args,capture_output=True,text=True,check=True,timeout=25)
                channels={}
                for label,pattern in (("log",LOG),("metadata",META)):
                    boundaries={"start":[],"end":[]}
                    for line in result.stderr.splitlines():
                        m=pattern.match(line)
                        if m:boundaries[m[1]].append(frame_from_seconds(m[2],RATE))
                    channels[label]={**boundaries,**review(expected,boundaries["start"],boundaries["end"],len(samples))}
                rows.append({"tail":tail,"packet_frames":size,"frames":len(samples),"expected":expected,**channels})
    return {"cases":rows}

if __name__=="__main__":print(json.dumps(run(),indent=2,sort_keys=True))
