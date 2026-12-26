"""Native pipe-write control: keep one resampler session across chunks."""
import hashlib
import json
import struct
import subprocess
import tempfile
import threading

from chunk_resample_review import resample, compare


def resident(raw, byte_chunk, source_rate=44100, target_rate=48000):
    if not raw or len(raw)%2 or byte_chunk<=0 or len(raw)>200_000:
        raise ValueError("bounded complete PCM16 fixture required")
    cmd=["ffmpeg","-v","error","-f","s16le","-ar",str(source_rate),
         "-ac","1","-i","pipe:0","-ar",str(target_rate),"-ac","1","-f","s16le","pipe:1"]
    errors=[]; submitted=[]
    with tempfile.TemporaryFile() as output, tempfile.TemporaryFile() as err:
        proc=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=output,stderr=err,bufsize=0)
        def feed():
            try:
                with proc.stdin as pipe:
                    for offset in range(0,len(raw),byte_chunk):
                        block=memoryview(raw)[offset:offset+byte_chunk]
                        submitted.append(len(block))
                        while block:
                            written=pipe.write(block)
                            if written is None or written<=0:
                                raise OSError("short pipe write without progress")
                            block=block[written:]
            except Exception as exc:
                errors.append(exc)
        thread=threading.Thread(target=feed,daemon=True)
        thread.start()
        try:
            status=proc.wait(timeout=30)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
            raise
        finally:
            thread.join(timeout=5)
        if thread.is_alive() or errors or status!=0:
            err.seek(0)
            raise RuntimeError("resident resample failed")
        output.seek(0)
        result=output.read()
        if len(result)%2 or sum(submitted)!=len(raw):
            raise RuntimeError("incomplete stream")
    return result,submitted


def calibration(n):
    return struct.pack("<"+"h"*n,*[((i*7919+1234)%16001)-8000 for i in range(n)])


def replay():
    rows=[]
    for samples,chunk_samples in [(1470*20,1470),(1001*20,1001)]:
        raw=calibration(samples)
        whole=resample(raw,44100,48000)
        reset=compare(raw,44100,48000,chunk_samples)
        for size in (chunk_samples*2,chunk_samples*2+1,257):
            actual,submitted=resident(raw,size)
            rows.append({"source_samples":samples,"requested_bytes_per_write":size,
                         "submitted_blocks":len(submitted),
                         "odd_internal_cut_count":sum((i*size)%2!=0 for i in range(1,len(submitted))),
                         "output_samples":len(actual)//2,
                         "same_pcm_as_continuous":actual==whole,
                         "sha256":hashlib.sha256(actual).hexdigest(),
                         "reset_join_samples":reset["joined_samples"],
                         "reset_pcm_exact":reset["pcm_exact"]})
    return {"synthetic":True,"rows":rows}


if __name__=="__main__":
    print(json.dumps(replay(),indent=2))
