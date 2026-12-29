"""Native independent WAV decode comparison with exact-rate source grouping."""
import argparse
import json
from pathlib import Path

from replay_browser_decode_clock import BROWSER
from rational_frame_clock import reconcile

# Reuse exactly the small PCM WAV serializer used by the six-case probe.
WAV_HELPER = BROWSER.split(" const rows=[];")[0].split("async () => {",1)[1]
PROGRAM = "async () => {" + WAV_HELPER + r"""
 const n=2401,count=80,rate=44100;
 const ctx=new OfflineAudioContext(1,1,rate);
 const grid=createPcmRateGrid(sourceRate,rate);
 const all=new Int16Array(n*count),raw=[],aligned=[];
 const push=(roster,data)=>{if(data.length)roster.push(data)};
 for(let i=0;i<count;i++){
  const p=new Int16Array(n);p[100+i]=15000;p[n-100]=-15000;
  all.set(p,i*n);raw.push(p);push(aligned,grid.push(p));
 }
 const tail=grid.finish();
 if(tail.length!==0)throw Error("unexpected residual for exact total");
 // Compare original PCM before decode; no sample fabricated or omitted.
 let pos=0;
 for(const p of aligned)for(const x of p)if(x!==all[pos++])throw Error("source PCM changed");
 if(pos!==all.length)throw Error("incomplete source PCM");
 async function counts(roster){
  const lengths=[];
  for(let i=0;i<roster.length;i+=4){
   const bufs=await Promise.all(roster.slice(i,i+4).map(p=>ctx.decodeAudioData(wav(p))));
   for(const x of bufs){if(x.sampleRate!==rate)throw Error("wrong rate");lengths.push(x.length)}
  }
  return lengths;
 }
 const whole=(await ctx.decodeAudioData(wav(all))).length;
 const direct=await counts(raw),grouped=await counts(aligned);
 const sum=x=>x.reduce((a,b)=>a+b,0);
 const expected=all.length*rate/sourceRate;
 const sizes=[80,160,2400,2480,80000,192080];
 const calibration=[];
 for(const size of sizes){
  const decoded=(await ctx.decodeAudioData(wav(new Int16Array(size)))).length;
  calibration.push({source_frames:size,expected_frames:size*rate/sourceRate,decoded_frames:decoded});
 }
 const result={source_frames:all.length,source_rate:sourceRate,output_rate:rate,
  packets:count,quantum:grid.quantum,source_pcm_exact:true,
  decoded_whole:whole,decoded_direct:sum(direct),decoded_aligned:sum(grouped),
  direct_counts:direct,aligned_counts:grouped,aligned_source_widths:aligned.map(p=>p.length),
  direct_length_histogram:Object.fromEntries([...new Set(direct)].map(n=>[n,direct.filter(x=>x===n).length])),
  aligned_source_histogram:Object.fromEntries([...new Set(aligned.map(p=>p.length))].map(n=>[n,aligned.filter(p=>p.length===n).length])),
  residual:tail.length,expected_frames:expected,calibration,
  whole_matches_expected:whole===expected,aligned_matches_expected:sum(grouped)===expected,
  aligned_matches_whole:sum(grouped)===whole};
 // Preserve negative evidence; an equality claim must use the returned verdict.
 // Source conservation and actual decoder sample rates remain required above.
 return result;
}"""

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--chrome",required=True);p.add_argument("--require-aligned-clock",action="store_true");p.add_argument("--require-source-clock",action="store_true");a=p.parse_args()
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=a.chrome,headless=True)
        try:
            page=browser.new_page();page.route("**/*",lambda route:route.abort())
            page.add_script_tag(content=Path(__file__).with_name("pcm_rate_grid.js").read_text())
            result=page.evaluate(PROGRAM)
            def check(widths,counts):
                return reconcile(dict(source_rate=result["source_rate"],output_rate=result["output_rate"],source_frames=widths),
                                 [dict(ordinal=i,decoded_frames=n) for i,n in enumerate(counts)])
            clocks={
                "direct":check([2401]*result["packets"],result["direct_counts"]),
                "aligned":check(result["aligned_source_widths"],result["aligned_counts"]),
                "whole":check([result["source_frames"]],[result["decoded_whole"]])}
            print(json.dumps({"browser":browser.version,"result":result,"clock_receipts":clocks},indent=2),flush=True)
        finally:browser.close()
    if a.require_aligned_clock and not (result["aligned_matches_whole"] and result["aligned_matches_expected"]):
        raise SystemExit(1)
    if a.require_source_clock and not clocks["aligned"]["matched"]:
        raise SystemExit(1)

if __name__=="__main__":main()
