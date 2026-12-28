"""Actual Agents SDK 0.27.0 versus standalone bounded admission.
Fictional PCM sample IDs only, no speech, provider, or network."""
import asyncio
import hashlib
import inspect
import json
import os
import struct
from importlib.metadata import version
from pathlib import Path

for name in ("ALL_PROXY","all_proxy","HTTP_PROXY","http_proxy","HTTPS_PROXY","https_proxy","OPENAI_API_KEY"):
    os.environ.pop(name,None)
from agents import set_tracing_disabled
from agents.voice import TTSModelSettings, VoicePipelineConfig
from agents.voice.result import StreamedAudioResult
from agents.voice.events import VoiceStreamEventAudio

from ordered_audio_window import ordered_audio

PIN="07ccbdc3461ff64adcaf0f87ec93279376acb3bb760f47547fd1de3bdacfca91"
CHUNKS=8
BYTES=2048
def pcm(segment, ordinal):
    return struct.pack("<h",segment*CHUNKS+ordinal)*(BYTES//2)

class Synthetic:
    model_name="fictional"
    def __init__(self):
        self.started=0; self.active=0; self.peak=0; self.generated=0
        self.gate=asyncio.Event()
    async def run(self,text,settings=None):
        self.started+=1; self.active+=1; self.peak=max(self.peak,self.active)
        try:
            await self.gate.wait()
            for ordinal in range(CHUNKS):
                self.generated+=1
                yield pcm(int(text),ordinal)
                await asyncio.sleep(0)
        finally: self.active-=1

async def wait_until(p):
    async with asyncio.timeout(5):
        while not p(): await asyncio.sleep(0)

async def baseline(n):
    synth=Synthetic()
    settings=TTSModelSettings(buffer_size=1,text_splitter=lambda text:(text,""))
    result=StreamedAudioResult(synth,settings,VoicePipelineConfig(
        tracing_disabled=True,trace_include_sensitive_data=False,
        trace_include_sensitive_audio_data=False))
    async def produce():
        for i in range(n): await result._add_text(str(i))
        await result._turn_done()
        await result._done()
    task=asyncio.create_task(produce());result._set_task(task)
    await wait_until(lambda:synth.started==n)
    synth.gate.set()
    await asyncio.wait_for(task,5)
    backlog=sum(event.data.nbytes for event in result._queue._queue
                if isinstance(event,VoiceStreamEventAudio))
    chunks=[]
    async for event in result.stream():
        if isinstance(event,VoiceStreamEventAudio): chunks.append(event.data.tobytes())
    expected=[pcm(i,j) for i in range(n) for j in range(CHUNKS)]
    assert chunks==expected and synth.active==0
    return {"segments":n,"peak_active":synth.peak,"paused_queue_bytes":backlog,
            "pcm_exact":True,"all_tasks_settled":True}

async def bounded(n,cancel=False):
    synth=Synthetic()
    observed=[]
    s=ordered_audio(range(n),synth.run,window=3,queue_chunks=2,max_bytes=BYTES,
                    observer=lambda a,q:observed.append((a,q)))
    first=asyncio.create_task(anext(s))
    await wait_until(lambda:synth.started==min(n,3))
    synth.gate.set()
    chunks=[await first]
    # Every active producer has filled its queue and is blocked at put.
    # First segment has one extra generated chunk due to the first consume.
    await wait_until(lambda:synth.generated==min(n,3)*3+1)
    generated=synth.generated
    if cancel: await s.aclose()
    else:
        async for b in s: chunks.append(b)
        assert chunks==[pcm(i,j) for i in range(n) for j in range(CHUNKS)]
    assert synth.active==0 and max(q for _,q in observed)<=6
    return {"segments":n,"cancelled":cancel,"peak_active":synth.peak,
            "paused_generated_bytes":generated*BYTES,"queue_bound_respected":True,
            "pcm_exact":not cancel,"all_tasks_settled":True,"started":synth.started}

async def main():
    if version("openai-agents")!="0.27.0" or hashlib.sha256(
        Path(inspect.getfile(StreamedAudioResult)).read_bytes()).hexdigest()!=PIN:
        raise RuntimeError("SDK pin mismatch")
    set_tracing_disabled(True)
    rows=[]
    for n in [8,32,128]:
        rows.append({"sdk":await baseline(n),"bounded":await bounded(n),
                     "bounded_cancel":await bounded(n,True)})
    print(json.dumps({"sdk_version":"0.27.0","source_sha256":PIN,
                      "model_called":False,"cases":rows},indent=2))
if __name__=="__main__": asyncio.run(main())
