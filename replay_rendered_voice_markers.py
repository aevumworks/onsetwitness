"""Native OfflineAudioContext renders diagnostic markers, then checks actual PCM WAV."""
import argparse,hashlib,json,struct,tempfile,subprocess,sys,wave
from pathlib import Path

def pattern(seed):
    return [((seed*997+i*137+i*i*29)%1009+1)*(1 if (i+seed)%2 else -1) for i in range(128)]
MARKERS=[{"id":name,"owner":owner,"kind":kind,"samples":pattern(seed)} for seed,(name,owner,kind) in enumerate((("progress","A","progress"),("a_head","A","answer"),("a_tail","A","answer"),("b_head","B","answer")),1)]

RENDER=r"""async ({markers,mode})=>{
 const rate=48000,length=2048;
 const ctx=new OfflineAudioContext(1,length,rate);
 const schedule=createVoiceSchedule(ctx,node=>node.connect(ctx.destination));
 const data=id=>Float32Array.from(markers.find(m=>m.id===id).samples,x=>x/32768);
 const a=schedule.begin("A",0,rate);
 if(mode==="early" || mode==="final_only" || mode==="progress_only") {
   schedule.schedule(a,data("progress"));
   if(mode==="early")schedule.schedule(a,data("a_head"));
   const pause=ctx.suspend(768/rate),render=ctx.startRendering();
   await pause;
   if(mode==="early")schedule.schedule(a,data("a_tail"));
   if(mode==="final_only"){schedule.schedule(a,data("a_head"));schedule.schedule(a,data("a_tail"));}
   await ctx.resume();return Array.from((await render).getChannelData(0));
 }
 schedule.schedule(a,data("a_head"));schedule.schedule(a,data("a_tail"));
 if(mode==="wrong_owner_mix") {
   // Deliberate negative control: an independent test source mixed into
   // the selected-agent receiver's output, not an actual app or service.
   const b=ctx.createBuffer(1,128,rate);b.copyToChannel(data("b_head"),0);
   const node=ctx.createBufferSource();node.buffer=b;node.connect(ctx.destination);node.start(384/rate);
   return Array.from((await ctx.startRendering()).getChannelData(0));
 }
 const pause=ctx.suspend(128/rate),render=ctx.startRendering();await pause;
 if(mode==="cancel_clean") {
   schedule.begin("B",128,rate);
   if(schedule.schedule(a,data("a_tail"))!==null)throw Error("stale grant accepted");
 }
 // Negative control leaves previously queued answer audio unrevoked.
 await ctx.resume();return Array.from((await render).getChannelData(0));
}"""

def replay(chrome):
    from playwright.sync_api import sync_playwright
    root=Path(__file__).resolve().parent;results=[]
    with sync_playwright() as pw, tempfile.TemporaryDirectory() as td:
        d=Path(td);browser=pw.chromium.launch(executable_path=chrome,headless=True)
        try:
            page=browser.new_page();page.add_script_tag(content=(root/"browser_voice_schedule.js").read_text())
            for mode,code in (("early",0),("final_only",1),("progress_only",1),("cancel_clean",0),("cancel_naive",1),("wrong_owner_mix",1)):
                samples=page.evaluate(RENDER,{"markers":MARKERS,"mode":mode})
                pcm=[round(x*32768) for x in samples]
                assert len(pcm)==2048 and all(-32768<=v<=32767 and v/32768==x for v,x in zip(pcm,samples))
                plan={"sample_rate":48000,"frames":2048,"owner":"A","final_frame":None if mode.startswith("cancel") else 512,
                     "cancel_frame":128 if mode.startswith("cancel") else None,"markers":MARKERS,
                     "required":["a_head"] if mode.startswith("cancel") else ["a_head","a_tail"]}
                p=d/"plan.json";p.write_text(json.dumps(plan,sort_keys=True),encoding="utf8");pin=hashlib.sha256(p.read_bytes()).hexdigest()
                wav=d/(mode+".wav")
                with wave.open(str(wav),"wb") as f:
                    f.setparams((1,2,48000,0,"NONE","not compressed"));f.writeframes(struct.pack("<"+"h"*len(pcm),*pcm))
                before=hashlib.sha256(wav.read_bytes()).hexdigest()
                r=subprocess.run([sys.executable,"-S","-B",str(root/"voice_stream_marker_receipt.py"),str(p),str(wav),"--require-plan-sha256",pin],capture_output=True,timeout=8)
                report=json.loads(r.stdout);assert r.returncode==code,(mode,report)
                assert hashlib.sha256(wav.read_bytes()).hexdigest()==before
                results.append({"case":mode,"exit":code,"report":report})
        finally:browser.close()
    return {"actual_offline_renderer":True,"hardware_audio":False,"cases":results}
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--chrome",required=True);a=p.parse_args()
    print(json.dumps(replay(a.chrome),sort_keys=True,indent=2))
