"""Local sample-peak and explicit 4x FFmpeg float-resample headroom check."""
import argparse
import json
import math
from pathlib import Path
import struct
import subprocess

from onset import read_wav

MAX_INPUT_BYTES=2*1024*1024
MAX_FRAMES=1_000_000


def check(path):
    if not path.is_file() or path.stat().st_size>MAX_INPUT_BYTES:
        raise ValueError('expected a small local PCM16 WAV')
    rate,samples=read_wav(path)
    if not 8000<=rate<=48000 or not 0<len(samples)<=MAX_FRAMES:
        raise ValueError('expected 8–48 kHz and at most 1,000,000 mono frames')
    data=struct.pack(f'<{len(samples)}h',*samples)
    # Feed the already validated PCM bytes, not the source path, to FFmpeg.
    # Float output is deliberate: integer output can hide over-range values.
    proc=subprocess.run(['ffmpeg','-v','error','-nostdin','-protocol_whitelist','pipe',
                        '-f','s16le','-ar',str(rate),'-ac','1','-i','pipe:0',
                        '-af',f'aformat=sample_fmts=flt,aresample={rate*4}:osf=flt',
                        '-f','f32le','pipe:1'],input=data,capture_output=True,timeout=60,check=True)
    if len(proc.stdout)!=len(samples)*4*4:
        raise ValueError('unexpected 4x resampled sample count; review unavailable')
    peak=0.0;above=0
    for (sample,) in struct.iter_unpack('<f',proc.stdout):
        if not math.isfinite(sample):raise ValueError('nonfinite resampler output')
        level=abs(sample);peak=max(peak,level);above+=level>1.0
    base=max(map(abs,samples))/32768
    return {'source_sample_rate':rate,'source_samples':len(samples),'source_peak':base,
            'source_samples_at_integer_rails':sum(x in (-32768,32767) for x in samples),
            'resample_rate':rate*4,'resampled_samples':len(samples)*4,
            'resampled_float_peak':peak,'resampled_peak_dbfs':20*math.log10(peak) if peak else None,
            'resampled_samples_above_one':above,'resampled_exceeds_full_scale':bool(above)}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('wav',type=Path);args=p.parse_args()
    try:r=check(args.wav)
    except (OSError, ValueError, subprocess.SubprocessError) as e:p.error(str(e))
    print(json.dumps(r,indent=2));return int(r['resampled_exceeds_full_scale'])


if __name__=='__main__':raise SystemExit(main())
