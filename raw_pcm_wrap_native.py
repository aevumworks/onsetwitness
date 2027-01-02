"""Actual libsndfile raw and delivered WAVE reads of invented sample bytes."""
import hashlib
import io
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

from raw_pcm_wrap import WIDTH,wrap

def digest(data):
    return hashlib.sha256(data).hexdigest()

def fixture(encoding,endian,channels,frames):
    width=WIDTH[encoding]
    levels=[0,1,127,128,255] if encoding=="PCM_U8" else [-(1<<(8*width-1)),-1,0,1,(1<<(8*width-1))-1]
    values=[levels[(i*3+frames)%len(levels)] for i in range(channels*frames)]
    raw=b"".join(v.to_bytes(width,endian,signed=encoding!="PCM_U8") for v in values)
    expected=[((v-128) if encoding=="PCM_U8" else v)<<(32-8*width) for v in values]
    return raw,expected

def replay():
    import soundfile as sf
    records=[]
    for encoding in WIDTH:
        for endian in ("little","big"):
            for channels in (1,2):
                for frames in (1,2,3,7,8,17):
                    raw,expected=fixture(encoding,endian,channels,frames)
                    wav=wrap(raw,8000,channels,encoding,endian)
                    with sf.SoundFile(io.BytesIO(raw),mode="r",samplerate=8000,channels=channels,format="RAW",subtype=encoding,endian=endian) as f:
                        native=f.read(dtype="int32",always_2d=True).ravel().tolist()
                    with sf.SoundFile(io.BytesIO(raw),mode="r",samplerate=8000,channels=channels,format="RAW",subtype=encoding,endian=endian) as f:
                        blocks=[]
                        for request in (1,2,3,20):
                            chunk=f.buffer_read(request,dtype="int32")
                            blocks.extend(struct.unpack("="+str(len(chunk)//4)+"i",chunk))
                    with sf.SoundFile(io.BytesIO(wav),mode="r") as f:
                        actual=f.read(dtype="int32",always_2d=True).ravel().tolist()
                        valid=f.channels==channels and f.samplerate==8000 and f.frames==frames
                    assert native==expected and blocks==expected and actual==expected and valid,(encoding,endian,channels,frames,native,expected)
                    records.append({"encoding":encoding,"endian":endian,"channels":channels,"frames":frames,"wave":digest(wav)})
    deliveries=[]
    with tempfile.TemporaryDirectory() as d:
        root=Path(d)
        for encoding in WIDTH:
            raw,expected=fixture(encoding,"big",1,7)
            source=root/(encoding+".raw");source.write_bytes(raw)
            plan=root/(encoding+".json");out=root/(encoding+".wav")
            plan_bytes=json.dumps({"rate":8000,"channels":1,"encoding":encoding,"endian":"big","source_sha256":digest(raw)}).encode()
            plan.write_bytes(plan_bytes)
            command=[sys.executable,"-S","-B","raw_pcm_wrap.py",str(source),str(plan),str(out),"--plan-sha256",digest(plan_bytes)]
            result=subprocess.run(command,capture_output=True,timeout=15)
            assert result.returncode==0,result.stdout
            before=out.read_bytes()
            with sf.SoundFile(out) as f:
                assert f.read(dtype="int32").tolist()==expected
            assert subprocess.run(command,capture_output=True,timeout=15).returncode==2
            assert source.read_bytes()==raw and plan.read_bytes()==plan_bytes and out.read_bytes()==before
            deliveries.append({"encoding":encoding,"wave":digest(before),"existing_refused":True})
    return {"soundfile":sf.__version__,"libsndfile":sf.__libsndfile_version__,"cases":len(records),"records_sha256":digest(json.dumps(records,sort_keys=True,separators=(",",":")).encode()),"deliveries":deliveries}

if __name__=="__main__":
    print(json.dumps(replay(),sort_keys=True,indent=2))
