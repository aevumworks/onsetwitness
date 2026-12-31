"""Native multi-track video decode; deterministic nonmusical PCM noise only."""
import hashlib,json,random,struct,subprocess,tempfile,wave
from pathlib import Path
from audio_track_receipt import capture,decode,review,RATE


def write(path,raw,ch=1):
    with wave.open(str(path),'wb') as w:w.setnchannels(ch);w.setsampwidth(2);w.setframerate(RATE);w.writeframes(raw)

def run():
    rows=[]
    with tempfile.TemporaryDirectory() as folder:
        d=Path(folder);a,b,src,wav=(d/n for n in ('a.wav','b.wav','test.mov','actual.wav'))
        for layout in ((1,1),(1,2),(2,1)):
            for j,(p,ch) in enumerate(zip((a,b),layout)):
                rng=random.Random(j+71);values=[rng.randrange(-4000,4001) for _ in range(4800*ch)]
                write(p,struct.pack('<%dh'%len(values),*values),ch)
            for default in (-1,0,1):
                subprocess.run(['ffmpeg','-nostdin','-v','error','-y','-i',str(a),'-i',str(b),'-f','lavfi','-i','color=c=black:s=32x32:r=10:d=0.1','-map','2:v','-map','0:a','-map','1:a','-c:v','mpeg4','-c:a','pcm_s16le','-disposition:a:0','default' if default==0 else '0','-disposition:a:1','default' if default==1 else '0',str(src)],check=True,capture_output=True,timeout=20)
                before=src.read_bytes();_,auto=decode(src,None);write(wav,auto)
                plans=[capture(src,i) for i in (0,1)];assert plans[0]['pcm_sha256']!=plans[1]['pcm_sha256']
                for i,plan in enumerate(plans):
                    r=review(src,plan,wav)
                    _,explicit=decode(src,i);control=d/'explicit.wav';write(control,explicit);assert review(src,plan,control)['matched']
                    rows.append({'layout':list(layout),'default':default,'approved':i,**r})
                assert before==src.read_bytes()
    return {'cases':len(rows),'automatic_mismatches':sum(not r['matched'] for r in rows),'controls_passed':len(rows),'all_frame_counts_match':all(r['frames_match'] for r in rows),'rows_sha256':hashlib.sha256(json.dumps(rows,sort_keys=True,separators=(',',':')).encode()).hexdigest(),'rows':rows}
if __name__=='__main__':print(json.dumps(run(),sort_keys=True,indent=2))
