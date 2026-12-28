"""Native offline scheduling of incremental same-grant diagnostic markers."""
import argparse
import json
from pathlib import Path
from linear_2x_marker import Linear2xMarker

def fixture():
    # Invented nonmusical dyadic marker amplitudes, no waveform source file.
    source=[((i*17+i*i*3)%13-6)/16 for i in range(384)]
    marker=Linear2xMarker();g=marker.begin()
    chunks=[marker.push(g,source[:129]),marker.push(g,source[129:257]),
            marker.push(g,source[257:])+marker.finish(g)]
    assert [len(c) for c in chunks]==[256,256,256]
    return {"source":source,"chunks":chunks}

BROWSER=r"""async fixture=>{
 const rate=48000,length=1152;
 const ref=new OfflineAudioContext(1,length,rate);
 const b=ref.createBuffer(1,fixture.source.length,24000);b.copyToChannel(Float32Array.from(fixture.source),0);
 const node=ref.createBufferSource();node.buffer=b;node.connect(ref.destination);node.start(0);
 const reference=Array.from((await ref.startRendering()).getChannelData(0));
 const rows=[];
 for(const late of [false,true]){
  const ctx=new OfflineAudioContext(1,length,rate);
  const scheduler=createVoiceSchedule(ctx,node=>node.connect(ctx.destination));
  // Diagnostic chunks are already at target-rate; do not reinterpolate.
  const grant=scheduler.begin("fixture",0,rate);
  const positions=[scheduler.schedule(grant,Float32Array.from(fixture.chunks[0]))];
  const s1=ctx.suspend((late?384:128)/rate),s2=ctx.suspend((late?512:384)/rate),render=ctx.startRendering();
  await s1;positions.push(scheduler.schedule(grant,Float32Array.from(fixture.chunks[1])));
  await ctx.resume();await s2;positions.push(scheduler.schedule(grant,Float32Array.from(fixture.chunks[2])));
  await ctx.resume();const samples=Array.from((await render).getChannelData(0));
  rows.push({late,positions,samples});
 }
 return {reference,rows};
}"""

def verify(data):
    reference=data["reference"]
    out=[]
    for r in data["rows"]:
        sample=r["samples"];late=r["late"]
        expected=reference if not late else reference[:256]+[0]*128+reference[256:-128]
        assert len(sample)==len(expected) and sample==expected
        positions=r["positions"]
        assert [x["startFrame"] for x in positions]==([0,384,640] if late else [0,256,512])
        assert [x["endFrame"] for x in positions]==([256,640,896] if late else [256,512,768])
        out.append({"late":late,"starts":[x["startFrame"] for x in positions],
                    "ends":[x["endFrame"] for x in positions],
                    "gap_frames":128 if late else 0,"matches_contiguous_reference":sample==reference,
                    "matches_independent_shifted_or_contiguous_oracle":True})
    return {"source_rate":24000,"context_rate":48000,"source_samples":384,"reference_frames":768,"cases":out,
            "actual_offline_renderer":True,"hardware_audio":False}

def main():
    p=argparse.ArgumentParser();p.add_argument("--chrome",required=True);a=p.parse_args()
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=a.chrome,headless=True)
        try:
            page=browser.new_page();page.add_script_tag(content=Path(__file__).with_name("browser_voice_schedule.js").read_text())
            result=page.evaluate(BROWSER,fixture())
        finally:browser.close()
    print(json.dumps(verify(result),sort_keys=True))
if __name__=="__main__":main()
