"""Actual offline Chromium same-grant resampling partition control."""
import argparse
import json
from pathlib import Path
from linear_2x_marker import Linear2xMarker

BROWSER=r"""async diagnostics=>{
 const signals={moving:[0,.25,.25,-.25,-.25,0],constant:Array(6).fill(.25)};
 const parts=[[6],[3,3],[2,2,2]];
 const rows=[];
 for(const rate of [24000,48000])for(const [label,signal] of Object.entries(signals))for(const partition of parts){
  const ctx=new OfflineAudioContext(1,signal.length*48000/rate,48000);
  const scheduler=createVoiceSchedule(ctx,node=>node.connect(ctx.destination));
  const grant=scheduler.begin("fixture",0,rate);
  let start=0;
  for(const n of partition){
   const r=scheduler.schedule(grant,Float32Array.from(signal.slice(start,start+n)));
   if(r.startFrame!==start*48000/rate)throw Error("noncontiguous schedule");
   start+=n;
  }
  const data=Array.from((await ctx.startRendering()).getChannelData(0));
  rows.push({rate,label,partition,frames:data});
 }
 for(const d of diagnostics){
  const ctx=new OfflineAudioContext(1,d.values.length,48000);
  const scheduler=createVoiceSchedule(ctx,node=>node.connect(ctx.destination));
  const grant=scheduler.begin("diagnostic",0,48000);
  scheduler.schedule(grant,Float32Array.from(d.values));
  rows.push({rate:24000,label:d.label,partition:d.partition,diagnostic:true,frames:Array.from((await ctx.startRendering()).getChannelData(0))});
 }
 return rows;
}"""

def verify(rows):
    references={}
    out=[]
    for row in rows:
        key=(row["rate"],row["label"])
        if row["partition"]==[6] and not row.get("diagnostic"):references[key]=row["frames"]
        ref=references[key];data=row["frames"]
        if len(ref)!=len(data):raise ValueError("duration changed")
        diffs=[[i,a,b] for i,(a,b) in enumerate(zip(ref,data)) if a!=b]
        out.append({"source_rate":key[0],"signal":key[1],"partition":row["partition"],"frames":len(data),"differences":diffs,"diagnostic":bool(row.get("diagnostic"))})
    expected=[[[5,0,.25]],[[3,.25,.375],[7,-.25,-.5]]]
    assert [r["differences"] for r in out[:3]]==[[],*expected]
    assert all(not r["differences"] for r in out[3:])
    return out

def diagnostics():
    rows=[]
    for part in ([3,3],[2,2,2]):
        r=Linear2xMarker();g=r.begin();source=[0,.25,.25,-.25,-.25,0];values=[];start=0
        for n in part:values+=r.push(g,source[start:start+n]);start+=n
        values+=r.finish(g)
        rows.append({"label":"moving","partition":part,"values":values})
    return rows

def main():
    p=argparse.ArgumentParser();p.add_argument("--chrome",required=True);a=p.parse_args()
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=a.chrome,headless=True)
        try:
            page=browser.new_page()
            page.add_script_tag(content=Path(__file__).with_name("browser_voice_schedule.js").read_text())
            rows=page.evaluate(BROWSER,diagnostics())
        finally:browser.close()
    print(json.dumps(verify(rows),sort_keys=True))
if __name__=="__main__":main()
