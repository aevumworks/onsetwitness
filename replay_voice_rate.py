"""Native OfflineAudioContext source-rate versus output-rate control."""
import argparse
import json
from pathlib import Path
def main():
    p=argparse.ArgumentParser();p.add_argument("--chrome",required=True);a=p.parse_args()
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=a.chrome,headless=True)
        try:
            page=browser.new_page()
            page.add_script_tag(content=Path(__file__).with_name("browser_voice_schedule.js").read_text())
            rows=page.evaluate(Path(__file__).with_suffix(".js").read_text())
        finally:browser.close()
    for r in rows["rows"]:
        width=480 if r["preserve"] else r["source_frames"]
        assert r["first"]==[128,128+width,width] and r["second"]==[128+width,128+2*width,width]
        assert r["reported_end"]==128+2*width
    assert rows["fractional_chunk_refused"] is True
    print(json.dumps(rows,sort_keys=True))
if __name__=="__main__":main()
