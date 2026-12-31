"""Synthetic PCM16 diagnostic playback traces, not speech or hardware measurements."""
import hashlib,json,struct,subprocess,sys,tempfile,wave
from pathlib import Path

def pattern(seed):
    # Independent nonmusical exact integer marker; no song, voice or device.
    return [((seed*997+i*137+i*i*29)%1009+1)*(1 if (i+seed)%2 else -1) for i in range(32)]
MARKERS=[{"id":name,"owner":owner,"kind":kind,"samples":pattern(seed)}
         for seed,(name,owner,kind) in enumerate((("progress","A","progress"),("a_head","A","answer"),("a_tail","A","answer"),("b_head","B","answer")),1)]

def trial():
    matrix=[
      ("real_stream",600,None,["a_head","a_tail"],[(10,"progress"),(100,"a_head"),(700,"a_tail")],0),
      ("progress_then_final",600,None,["a_head","a_tail"],[(10,"progress"),(650,"a_head"),(700,"a_tail")],1),
      ("progress_only",600,None,["a_head","a_tail"],[(10,"progress")],1),
      ("wrong_agent",600,None,["a_head","a_tail"],[(50,"b_head"),(100,"a_head"),(700,"a_tail")],1),
      ("cancel_leak",None,450,["a_head"],[(100,"a_head"),(500,"a_tail")],1),
      ("cancel_clean",None,450,["a_head"],[(100,"a_head")],0),
      ("cancel_crossing",None,450,["a_head"],[(100,"a_head"),(440,"a_tail")],1),
      ("unknown_audio",600,None,["a_head","a_tail"],[(100,"a_head"),(700,"a_tail")],1),
      ("duplicate_answer",600,None,["a_head","a_tail"],[(100,"a_head"),(150,"a_head"),(700,"a_tail")],1),
      ("reordered_answer",600,None,["a_head","a_tail"],[(100,"a_tail"),(700,"a_head")],1),
      ("wrong_rate",600,None,["a_head","a_tail"],[(100,"a_head"),(700,"a_tail")],2),
      ("wrong_pin",600,None,["a_head","a_tail"],[(100,"a_head"),(700,"a_tail")],2),
    ]
    with tempfile.TemporaryDirectory() as td:
        d=Path(td);rows=[]
        for name,final,cancel,req,events,code in matrix:
            c={"sample_rate":16000,"frames":1000,"owner":"A","final_frame":final,"cancel_frame":cancel,"markers":MARKERS,"required":req}
            plan=d/(name+".json");plan.write_text(json.dumps(c,sort_keys=True),encoding="utf8");pin=hashlib.sha256(plan.read_bytes()).hexdigest()
            samples=[0]*1000
            for start,ident in events:
                marker=next(m["samples"] for m in MARKERS if m["id"]==ident)
                assert not any(samples[start:start+len(marker)])
                samples[start:start+len(marker)]=marker
            if name=="unknown_audio":samples[900]=99
            path=d/(name+".wav")
            with wave.open(str(path),"wb") as f:
                f.setparams((1,2,8000 if name=="wrong_rate" else 16000,0,"NONE","not compressed"))
                f.writeframes(struct.pack("<"+"h"*len(samples),*samples))
            before=hashlib.sha256(path.read_bytes()).hexdigest()
            r=subprocess.run([sys.executable,"-S","-B",str(Path(__file__).with_name("voice_stream_marker_receipt.py")),str(plan),str(path),
                "--require-plan-sha256","0"*64 if name=="wrong_pin" else pin],capture_output=True,timeout=8)
            report=json.loads(r.stdout);assert r.returncode==code,(name,report)
            assert hashlib.sha256(path.read_bytes()).hexdigest()==before and hashlib.sha256(plan.read_bytes()).hexdigest()==pin
            rows.append({"case":name,"exit":code,"report":report})
        return {"cases":rows,"source_files_unchanged":True,"actual_wav_write_read":True,"actual_agent_or_hardware_test":False}
if __name__=="__main__":print(json.dumps(trial(),sort_keys=True,indent=2))
