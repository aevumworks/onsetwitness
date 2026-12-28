"""Native OfflineAudioContext rendering; independent per-frame oracle."""
import argparse
import json
from pathlib import Path

def samples(runs,n):
    out=[]
    for start,end,v in runs:
        if start!=len(out) or end<=start or end>n:
            raise ValueError("run coverage")
        out.extend([v]*(end-start))
    if len(out)!=n:raise ValueError("incomplete channel")
    return out

def verify(data):
    n=data["frames"]
    assert data["rate"]==48000 and n==1280 and not data["hardware_audio"]
    rows=[]
    for item in data["cases"]:
        assert item["suspension_frame"]==256
        old,new,mix=[samples(ch,n) for ch in item["channels"]]
        stop,reset=item["stop"],item["reset"]
        reference_old=[.25 if i<(256 if stop else 512) else .5 if not stop and 512<=i<768 else 0 for i in range(n)]
        start=384 if reset else 768
        reference_new=[-.25 if start<=i<start+256 else 0 for i in range(n)]
        assert old==reference_old and new==reference_new and mix==[a+b for a,b in zip(old,new)]
        target_old=[.25 if i<256 else 0 for i in range(n)]
        target_new=[-.25 if 384<=i<640 else 0 for i in range(n)]
        target_mix=[a+b for a,b in zip(target_old,target_new)]
        rows.append({"stop":stop,"reset":reset,"stale_old_frames":sum(v!=0 for v in old[256:]),
                     "new_onset":next(i for i,v in enumerate(new) if v),
                     "mixed_target_mismatches":sum(a!=b for a,b in zip(mix,target_mix)),
                     "matches_intent":old==target_old and new==target_new and mix==target_mix})
    assert sum(r["matches_intent"] for r in rows)==1
    c=data["consecutive"];assert c["suspension_frames"]==[256,512]
    actual=[samples(ch,n) for ch in c["channels"]]
    expected=[[.25 if i<256 else 0 for i in range(n)],
              [-.25 if 384<=i<512 else 0 for i in range(n)],
              [.125 if 640<=i<896 else 0 for i in range(n)]]
    assert actual==expected+[[sum(x) for x in zip(*expected)]]
    return {"rate":48000,"frames":n,"actual_offline_renderer":True,"hardware_audio":False,
            "cases":rows,"consecutive":{"suspension_frames":[256,512],"prior_active_and_future_stopped":True,
                                        "all_channel_frames_match":True,"new_onset":640}}

def main():
    p=argparse.ArgumentParser();p.add_argument("--chrome",required=True);a=p.parse_args()
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=a.chrome,headless=True)
        try:
            page=browser.new_page()
            page.add_script_tag(content=Path(__file__).with_name("browser_voice_schedule.js").read_text())
            source=Path(__file__).with_suffix(".js").read_text()
            data=page.evaluate(source)
        finally:browser.close()
    print(json.dumps(verify(data),indent=2))
if __name__=="__main__":main()
