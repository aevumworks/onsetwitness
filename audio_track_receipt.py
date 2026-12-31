"""Pin an explicitly selected local MOV/MP4 audio track and verify delivered mono PCM."""
import argparse,hashlib,json,re,struct,subprocess,tempfile
from pathlib import Path
from onset import read_wav

RATE=48000
MAX_FRAMES=10*RATE
MAX_SOURCE=16*1024*1024

def bounded(path,limit):
    with Path(path).open('rb') as f:data=f.read(limit+1)
    if not data or len(data)>limit:raise ValueError('input byte budget')
    return data

def digest(raw):return hashlib.sha256(raw).hexdigest()

def decode(path,ordinal):
    # Trusted ordinary files only. A temporary local snapshot and fixed MOV
    # demuxer avoid changing originals or using a network input. A decode
    # longer than ten seconds is rejected rather than accepted as a clip.
    source=bounded(path,MAX_SOURCE)
    if ordinal is not None and (type(ordinal) is not int or not 0<=ordinal<16):raise ValueError('audio ordinal')
    with tempfile.TemporaryDirectory() as folder:
        tmp=Path(folder)/'input.mov';tmp.write_bytes(source)
        args=['ffmpeg','-nostdin','-v','error','-protocol_whitelist','file,pipe','-f','mov','-i',str(tmp)]
        if ordinal is not None:args+=['-map',f'0:a:{ordinal}']
        args+=['-vn','-sn','-dn','-ac','1','-ar',str(RATE),'-t','10.1','-c:a','pcm_s16le','-f','s16le','-']
        p=subprocess.run(args,capture_output=True,timeout=20,check=True)
    if not 0<len(p.stdout)<=2*MAX_FRAMES or len(p.stdout)%2:raise ValueError('bounded complete decoded PCM required')
    return digest(source),p.stdout

def capture(path,ordinal):
    if type(ordinal) is not int:raise ValueError('explicit track ordinal required')
    source,raw=decode(path,ordinal)
    return {'source_sha256':source,'audio_ordinal':ordinal,'sample_rate':RATE,'frames':len(raw)//2,'pcm_sha256':digest(raw)}

def review(path,plan,wav):
    if type(plan) is not dict or set(plan)!={'source_sha256','audio_ordinal','sample_rate','frames','pcm_sha256'}:raise ValueError('complete track plan')
    if any(type(plan[k]) is not str or not re.fullmatch('[0-9a-f]{64}',plan[k]) for k in ('source_sha256','pcm_sha256')):raise ValueError('SHA-256 required')
    if type(plan['audio_ordinal']) is not int or not 0<=plan['audio_ordinal']<16 or type(plan['sample_rate']) is not int or plan['sample_rate']!=RATE or type(plan['frames']) is not int or not 1<=plan['frames']<=MAX_FRAMES:raise ValueError('track plan out of scope')
    if digest(bounded(path,MAX_SOURCE))!=plan['source_sha256']:raise ValueError('source pin mismatch')
    wave_bytes=bounded(wav,2*MAX_FRAMES+65536)
    with tempfile.TemporaryDirectory() as folder:
        snapshot=Path(folder)/"actual.wav";snapshot.write_bytes(wave_bytes)
        rate,samples=read_wav(snapshot)
    data=struct.pack('<%dh'%len(samples),*samples)
    rate_ok=rate==RATE;count_ok=len(samples)==plan['frames'];hash_ok=digest(data)==plan['pcm_sha256']
    return {'matched':rate_ok and count_ok and hash_ok,'audio_ordinal':plan['audio_ordinal'],'sample_rate_matches':rate_ok,'frames_match':count_ok,'pcm_matches':hash_ok}

def main():
    p=argparse.ArgumentParser(description=__doc__);s=p.add_subparsers(dest='mode',required=True)
    c=s.add_parser('capture');c.add_argument('source',type=Path);c.add_argument('--audio-ordinal',type=int,required=True)
    v=s.add_parser('verify');v.add_argument('source',type=Path);v.add_argument('plan',type=Path);v.add_argument('wav',type=Path);v.add_argument('--plan-sha256',required=True);a=p.parse_args()
    try:
        if a.mode=='capture':r=capture(a.source,a.audio_ordinal)
        else:
            raw=bounded(a.plan,65536)
            if digest(raw)!=a.plan_sha256:raise ValueError('plan pin mismatch')
            def unique(pairs):
                out={}
                for k,v in pairs:
                    if k in out:raise ValueError('duplicate field')
                    out[k]=v
                return out
            r=review(a.source,json.loads(raw,object_pairs_hook=unique),a.wav)
    except (ValueError,TypeError,OSError,subprocess.SubprocessError,struct.error):p.exit(2,'selected audio evidence unavailable\n')
    print(json.dumps(r,sort_keys=True));return 0 if a.mode=='capture' or r['matched'] else 1
if __name__=='__main__':raise SystemExit(main())
