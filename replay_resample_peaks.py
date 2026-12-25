"""Native FFmpeg peak replay on a synthetic, nonmusical calibration signal."""
import json
from pathlib import Path
import struct
import subprocess
from tempfile import TemporaryDirectory
import wave


def replay():
    result={}
    with TemporaryDirectory() as td:
        root=Path(td)
        for amp in (13000,26214):
            p=root/f'calibration-{amp}.wav'
            values=[amp,amp,-amp,-amp]*12000
            with wave.open(str(p),'wb') as out:
                out.setnchannels(1);out.setsampwidth(2);out.setframerate(48000)
                out.writeframes(struct.pack(f'<{len(values)}h',*values))
            before=p.read_bytes()
            # Explicit float resampler output, before conversion to integer PCM.
            ff=['ffmpeg','-v','error','-nostdin','-i',str(p),'-af',
                'aformat=sample_fmts=flt,aresample=192000:osf=flt']
            float_data=subprocess.check_output(ff+['-f','f32le','-'],timeout=30)
            int_data=subprocess.check_output(ff+['-f','s16le','-'],timeout=30)
            floats=struct.unpack(f'<{len(float_data)//4}f',float_data)
            ints=struct.unpack(f'<{len(int_data)//2}h',int_data)
            if len(floats)!=len(ints) or len(floats)!=192000:raise ValueError('unexpected sample length')
            result[str(amp)]={'source_samples':len(values),'source_peak':amp/32768,
                'source_samples_at_rails':sum(v in (-32768,32767) for v in values),
                'oversampled_count':len(floats),'oversampled_float_peak':max(map(abs,floats)),
                'interior_float_peak':max(map(abs,floats[1000:-1000])),
                'float_above_one':sum(abs(x)>1 for x in floats),
                'integer_at_rails':sum(y in (-32768,32767) for y in ints),
                'above_one_not_at_rail':sum(abs(x)>1 and y not in (-32768,32767) for x,y in zip(floats,ints)),
                'input_unchanged':p.read_bytes()==before}
    return result


if __name__=='__main__':print(json.dumps(replay(),indent=2))
