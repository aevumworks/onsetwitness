"""Measure independent complete WAV decode frame accounting, offline Chrome."""
import argparse
import json

BROWSER = r"""async () => {
 const sourceRate=24000;
 function wav(samples) {
  const b=new ArrayBuffer(44+samples.length*2),v=new DataView(b);
  const tag=(i,s)=>[...s].forEach((c,j)=>v.setUint8(i+j,c.charCodeAt(0)));
  tag(0,'RIFF');v.setUint32(4,b.byteLength-8,true);tag(8,'WAVE');
  tag(12,'fmt ');v.setUint32(16,16,true);v.setUint16(20,1,true);
  v.setUint16(22,1,true);v.setUint32(24,sourceRate,true);
  v.setUint32(28,sourceRate*2,true);v.setUint16(32,2,true);
  v.setUint16(34,16,true);tag(36,'data');v.setUint32(40,samples.length*2,true);
  for(let i=0;i<samples.length;i++)v.setInt16(44+i*2,samples[i],true);
  return b;
 }
 const rows=[];
 for(const rate of [24000,44100,48000])for(const n of [2400,2401]){
  const ctx=new OfflineAudioContext(1,1,rate);
  const clips=Array.from({length:4},(_,i)=>{
   const x=new Int16Array(n);x[100+i*50]=15000;x[n-100]=-15000;return x;
  });
  const all=new Int16Array(n*4);clips.forEach((x,i)=>all.set(x,i*n));
  const whole=await ctx.decodeAudioData(wav(all));
  const pieces=await Promise.all(clips.map(x=>ctx.decodeAudioData(wav(x))));
  const counts=pieces.map(x=>x.length);
  rows.push({source_rate:sourceRate,rate,source_frames_per_clip:n,
   whole_frames:whole.length,part_frames:counts,
   actual_rates:[whole.sampleRate,...pieces.map(x=>x.sampleRate)]});
 }
 return rows;
}"""

def reconcile(rows):
    expected={(r,n) for r in (24000,44100,48000) for n in (2400,2401)}
    result=[]
    for row in rows:
        r,n=row["rate"],row["source_frames_per_clip"]
        widths=row["part_frames"]
        if ((r,n) not in expected or row["source_rate"]!=24000
            or row["actual_rates"]!=[r]*5 or len(widths)!=4
            or any(type(v) is not int or v<=0 for v in [row["whole_frames"],*widths])):
            raise ValueError("unexpected decode evidence")
        expected.remove((r,n))
        cumulative=[0]
        for width in widths:
            cumulative.append(cumulative[-1]+width)
        ideal=[(i*n*r)//24000 for i in range(5)]
        result.append({**row,"joined_frames":sum(widths),
                       "whole_minus_joined":row["whole_frames"]-sum(widths),
                       "cumulative_frame_delta_vs_floor":[a-b for a,b in zip(cumulative,ideal)]})
    if expected:
        raise ValueError("missing decode evidence")
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--chrome",required=True);a=p.parse_args()
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=a.chrome,headless=True)
        try:
            page=browser.new_page()
            page.route("**/*",lambda route:route.abort())
            rows=reconcile(page.evaluate(BROWSER))
            print(json.dumps({"browser":browser.version,"observations":rows},indent=2))
        finally:browser.close()
    # The four exact-ratio controls must not lose frames. Fractional ratios
    # are measurements, not assertions about all browser implementations.
    for row in rows:
        if (row["source_frames_per_clip"]*row["rate"])%24000==0:
            if row["whole_minus_joined"]!=0:
                raise ValueError("exact-ratio control unexpectedly shifted")

if __name__=="__main__":main()
