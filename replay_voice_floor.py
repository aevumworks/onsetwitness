"""Actual loopback TCP with distinct speaker connections and delayed delivery.

Synthetic PCM identifiers only; no speech, real audio, or external service.
"""
import asyncio
import json
import struct
import hashlib
from voice_floor import VoiceFloor,Grant
from ordered_audio_window import ordered_audio


def pcm(speaker,sequence):
    # Same first chunk bytes across both speakers by design.
    return struct.pack("<h", sequence if sequence==0 else speaker*100+sequence)*32


async def run():
    floor=VoiceFloor(max_chunk_bytes=64)
    committed=[];legacy=[];legacy_closed=[];outcomes=[]
    done=set()
    async def handle(reader,writer):
        task=asyncio.current_task();done.add(task)
        try:
            while line:=await reader.readline():
                p=json.loads(line)
                g=Grant(p["generation"],p["owner"])
                if p["kind"]=="audio":
                    b=bytes.fromhex(p["pcm"])
                    verdict=floor.audio(g,p["seq"],b)
                    legacy.append((g.generation,g.owner,p["seq"],b.hex()))
                    if verdict=="accepted":committed.append((g.generation,g.owner,p["seq"],b.hex()))
                else:
                    verdict=floor.finish(g,p["count"])
                    legacy_closed.append((g.generation,g.owner))
                outcomes.append({"label":p["label"],"verdict":verdict})
                writer.write((verdict+"\n").encode());await writer.drain()
        finally:
            writer.close();await writer.wait_closed();done.discard(task)

    server=await asyncio.start_server(handle,"127.0.0.1",0,limit=4096)
    port=server.sockets[0].getsockname()[1]
    ar,aw=await asyncio.open_connection("127.0.0.1",port)
    br,bw=await asyncio.open_connection("127.0.0.1",port)
    async def send(reader,writer,grant,label,*,seq=None,data=None,count=None):
        event={"generation":grant.generation,"owner":grant.owner,"label":label}
        if count is None:
            event.update(kind="audio",seq=seq,pcm=data.hex())
        else:event.update(kind="terminal",count=count)
        writer.write((json.dumps(event)+"\n").encode());await writer.drain()
        answer=await reader.readline()
        if not answer:raise RuntimeError("receiver did not respond")
        return answer.decode().strip()
    async def synth(segment):
        for i in range(3):
            yield pcm(segment,i)
            await asyncio.sleep(0)
    try:
        # Actual bounded producer A. Its second chunk is already in a local
        # transport envelope. The interruption closes active synthesis, but
        # that previously constructed envelope can still arrive later.
        a=floor.begin("agent-A",expected_chunks=3)
        src=ordered_audio([1],synth)
        first=await anext(src);late=await anext(src)
        assert await send(ar,aw,a,"A_before_interrupt",seq=0,data=first)=="accepted"
        await src.aclose()
        prior=floor.receipt()
        b=floor.begin("agent-B",expected_chunks=3)
        src_b=ordered_audio([2],synth)
        new0=await anext(src_b);new1=await anext(src_b);new2=await anext(src_b)
        assert first==new0
        assert await send(br,bw,b,"B_first_same_bytes",seq=0,data=new0)=="accepted"
        assert await send(ar,aw,a,"A_late_audio",seq=1,data=late)=="stale_or_unknown_generation"
        assert await send(ar,aw,a,"A_late_terminal",count=3)=="stale_or_unknown_generation"
        assert await send(br,bw,Grant(b.generation,"agent-A"),"wrong_owner",seq=1,data=new1)=="wrong_owner"
        assert await send(br,bw,b,"B_gap",seq=2,data=new2)=="gap"
        assert await send(br,bw,b,"B_repeat",seq=0,data=new0)=="duplicate"
        assert await send(br,bw,b,"B_early_terminal",count=1)=="incomplete"
        assert await send(br,bw,b,"B_second",seq=1,data=new1)=="accepted"
        assert await send(br,bw,b,"B_third",seq=2,data=new2)=="accepted"
        await src_b.aclose()
        assert await send(br,bw,b,"B_correct_terminal",count=3)=="accepted"
        assert await send(br,bw,b,"B_duplicate_terminal",count=3)=="closed"
        assert await send(br,bw,b,"B_after_terminal",seq=3,data=pcm(2,3))=="closed"
        assert [(g,owner,seq) for g,owner,seq,_ in committed]==[
            (a.generation,"agent-A",0),(b.generation,"agent-B",0),
            (b.generation,"agent-B",1),(b.generation,"agent-B",2)]
        r=floor.receipt()
        assert r["sha256"]==hashlib.sha256(new0+new1+new2).hexdigest()
        print(json.dumps({"actual_loopback":True,"model_called":False,
            "legacy_audio_admissions":len(legacy),"guarded_audio_admissions":len(committed),
            "legacy_terminal_admissions":len(legacy_closed),"outcomes":outcomes,
            "interrupted_receipt":prior,"completed_receipt":r},indent=2))
    finally:
        for w in [aw,bw]:w.close()
        await asyncio.gather(aw.wait_closed(),bw.wait_closed())
        server.close();await server.wait_closed()
        if done: await asyncio.gather(*list(done))

if __name__=="__main__":asyncio.run(run())
