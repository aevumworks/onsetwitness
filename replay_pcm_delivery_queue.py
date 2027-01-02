"""Actual asyncio handoff plus diagnostic WAV receiver; no audio device."""
import asyncio
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import wave
from pcm_delivery_queue import PCMDeliveryQueue
from voice_stream_marker_trial import MARKERS

def pcm(name):
    marker=next(m["samples"] for m in MARKERS if m["id"]==name)
    return struct.pack("<"+"h"*len(marker),*marker)

async def scenario(guarded):
    q=PCMDeliveryQueue(max_queued_frames=64)
    g=q.begin("A",1,16000,expected_frames=64)
    assert q.enqueue(g,0,pcm("a_head"))=="accepted"
    h=q.reserve();status,head=q.commit(h);assert status=="committed"
    assert q.enqueue(g,1,pcm("a_tail"))=="accepted"
    assert q.finish(g,2)=="accepted"
    reserved=asyncio.Event();resume=asyncio.Event()
    async def downstream():
        r=q.reserve();reserved.set();await resume.wait()
        return q.commit(r) if guarded else ("unchecked",r.payload)
    waiting=asyncio.create_task(downstream())
    await reserved.wait()
    assert q.cancel(g)=="accepted"
    dropped=q.receipt()["dropped_frames"]
    # Same owner, distinct generation. This must not resurrect old reservation.
    q.begin("A",1,16000)
    resume.set()
    outcome,tail=await waiting
    return head,tail,outcome,dropped

def run():
    records=[]
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        for guarded in (False,True):
            head,tail,outcome,dropped=asyncio.run(scenario(guarded))
            frames=bytearray(1000*2);frames[100*2:100*2+len(head)]=head
            if tail:frames[500*2:500*2+len(tail)]=tail
            path=root/"observed.wav"
            with wave.open(str(path),"wb") as f:f.setparams((1,2,16000,0,"NONE","not compressed"));f.writeframes(frames)
            plan={"sample_rate":16000,"frames":1000,"owner":"A","final_frame":None,"cancel_frame":450,"markers":MARKERS,"required":["a_head"]}
            approved=root/"approved.json";approved.write_text(json.dumps(plan,sort_keys=True),encoding="utf8")
            pin=hashlib.sha256(approved.read_bytes()).hexdigest();before=path.read_bytes()
            p=subprocess.run([sys.executable,"-S","-B",str(Path(__file__).with_name("voice_stream_marker_receipt.py")),str(approved),str(path),"--require-plan-sha256",pin],capture_output=True,text=True)
            assert p.returncode==(0 if guarded else 1)
            assert path.read_bytes()==before
            records.append({"guarded":guarded,"consumer_outcome":outcome,"revoked_frames":dropped,"old_tail_bytes":len(tail),
                            "receipt_exit":p.returncode,"receipt":json.loads(p.stdout)})
    return {"records":records,"actual_asyncio_and_pcm_file":True,"physical_audio_test":False}
if __name__=="__main__":print(json.dumps(run(),indent=2,sort_keys=True))
