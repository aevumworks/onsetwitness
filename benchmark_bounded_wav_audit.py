"""Synthetic long PCM file, small window: measure reading only the exact extent."""
from pathlib import Path
import struct
import tempfile
import time
import tracemalloc
import wave

from onset import audit, audit_wav, read_wav


def replay(frames=2000000):
    with tempfile.TemporaryDirectory() as d:
        path=Path(d)/"diagnostic.wav"
        # Repeated integer diagnostic samples, no music or existing media.
        block=struct.pack("<"+"h"*1000,*[i%257-128 for i in range(1000)])
        with wave.open(str(path),"wb") as w:
            w.setnchannels(1);w.setsampwidth(2);w.setframerate(48000)
            for _ in range(frames//1000):w.writeframesraw(block)
        first=frames//2+123;last=first+240;window=960
        def baseline():
            rate,samples=read_wav(path)
            return rate,audit(samples,window,first,last,"1/1000")
        def bounded():
            return audit_wav(path,window,first,last,"1/1000")
        results=[];measurements={}
        for name,fn in (("whole_input",baseline),("selected_extent",bounded)):
            t=time.perf_counter();result=fn();elapsed=time.perf_counter()-t
            tracemalloc.start();again=fn();_,peak=tracemalloc.get_traced_memory();tracemalloc.stop()
            assert result==again
            results.append(result)
            measurements[name]={"seconds":round(elapsed,6),"peak_traced_bytes":peak}
        assert results[0]==results[1]
        return {"frames":frames,"selected_frames":last-first+window,"report":results[0][1],"measurements":measurements}


if __name__=="__main__":
    import json
    print(json.dumps(replay(),default=str,sort_keys=True,indent=2))
