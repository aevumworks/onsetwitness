"""Actual offline browser output after local PCM fragment assembly and interruption."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
from pcm_fragment_floor import PCMFragmentFloor

def markers(value,n):return struct.pack("<h",value)*n

def fixture():
    floor=PCMFragmentFloor()
    a=floor.begin("old",1,24000,expected_frames=385)
    first=markers(8192,256);second=markers(16384,128)
    def push(grant,start,data,stride):
        out=[];seq=start
        for i in range(0,len(data),stride):
            verdict,frames=floor.feed(grant,seq,data[i:i+stride])
            if verdict!="accepted":raise ValueError("fixture fragment refused")
            out.append(frames);seq+=1
        return b"".join(out),seq
    p,seq=push(a,0,first,7);q,seq=push(a,seq,second,5)
    assert p==first and q==second
    assert floor.feed(a,seq,b"\x11")==("accepted",b"")
    assert floor.receipt()["carry_bytes"]==1
    b=floor.begin("new",1,24000,expected_frames=128)
    assert floor.feed(a,seq+1,b"\x22")==("stale_or_closed",b"")
    new=markers(-8192,128)
    r,count=push(b,0,new,3)
    assert r==new and floor.finish(b,count)=="accepted"
    assert floor.receipt()["sha256"]==hashlib.sha256(new).hexdigest()
    assert floor.receipt()["carry_bytes"]==0
    return {"old":[list(struct.unpack("<"+"h"*(len(x)//2),x)) for x in (p,q)],
            "new":list(struct.unpack("<"+"h"*(len(r)//2),r)),
            "new_frames":floor.receipt()["frames"],"source_rate":24000}

BROWSER=r"""async (fixture)=>{
 const rate=48000,length=1280;
 const ctx=new OfflineAudioContext(3,length,rate);
 const bus=ctx.createChannelMerger(3);bus.connect(ctx.destination);
 const adapter=createVoiceSchedule(ctx,(node,owner)=>{
   node.connect(bus,0,owner==="old"?0:1);node.connect(bus,0,2);
 });
 const pcm=x=>Float32Array.from(x,n=>n/32768);
 const a=adapter.begin("old",0,fixture.source_rate);
 const first=adapter.schedule(a,pcm(fixture.old[0]));
 const second=adapter.schedule(a,pcm(fixture.old[1]));
 const suspension=ctx.suspend(256/rate),render=ctx.startRendering();
 await suspension;
 const b=adapter.begin("new",384,fixture.source_rate);
 if(adapter.schedule(a,pcm(fixture.old[0]))!==null)throw Error("stale scheduled buffer admitted");
 const third=adapter.schedule(b,pcm(fixture.new));await ctx.resume();
 const output=await render;
 const channels=Array.from({length:3},(_,c)=>Array.from(output.getChannelData(c)));
 return {first,second,third,channels};
}"""

def verify(data):
    assert data["first"]=={"startFrame":0,"endFrame":512}
    assert data["second"]=={"startFrame":512,"endFrame":768}
    assert data["third"]=={"startFrame":384,"endFrame":640}
    a,b,mix=data["channels"]
    # Different-rate native resampling can produce small edge ringing. Check
    # activation by threshold, plus exact silence in the excluded regions.
    assert all(v==0 for v in a[256:]) and all(v==0 for v in b[:384]+b[640:])
    active_a=[i for i,x in enumerate(a) if abs(x)>.125]
    active_b=[i for i,x in enumerate(b) if abs(x)>.125]
    assert active_a==list(range(256)) and active_b==list(range(384,640))
    assert all(abs(x-y-z)<1e-7 for x,y,z in zip(mix,a,b))
    return {"source_rate":24000,"context_rate":48000,"old_played_frames":len(active_a),
            "old_after_interrupt_frames":sum(x!=0 for x in a[256:]),"new_onset":active_b[0],
            "new_frames":len(active_b),"mixed_channel_agrees":True,"stale_fragment_rejected":True,
            "source_tail_discarded":True,"hardware_audio":False}

def main():
    p=argparse.ArgumentParser();p.add_argument("--chrome",required=True);a=p.parse_args()
    from playwright.sync_api import sync_playwright
    data=fixture()
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=a.chrome,headless=True)
        try:
            page=browser.new_page()
            page.add_script_tag(content=Path(__file__).with_name("browser_voice_schedule.js").read_text())
            result=page.evaluate(BROWSER,data)
        finally:browser.close()
    print(json.dumps(verify(result),sort_keys=True))
if __name__=="__main__":main()
