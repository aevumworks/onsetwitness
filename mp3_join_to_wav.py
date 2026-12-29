"""Publish an exact independently decoded MP3 segment timeline as a new PCM WAV."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import wave

from mp3_join_receipt import decode_roster,read_bounded,unique,RATES,MAX_SECONDS


def publish_pcm(output, rate, channels, pcm):
    if (type(rate) is not int or rate not in RATES or type(channels) is not int or channels not in (1,2)
            or type(pcm) is not bytes or len(pcm)%(2*channels)
            or not 1<=len(pcm)//(2*channels)<=MAX_SECONDS*rate):
        raise ValueError("bounded mono/stereo S16LE PCM required")
    output=Path(output).absolute()
    frames=len(pcm)//(2*channels)
    if output.suffix.lower()!=".wav":
        raise ValueError("new .wav output required")
    if os.path.lexists(output):
        raise FileExistsError("destination exists")
    # Prepare and validate a sibling file before publishing. No overwrite,
    # including a destination that appeared while the file was prepared.
    fd,name=tempfile.mkstemp(prefix=".mp3-join-",suffix=".wav",dir=output.parent)
    tmp=Path(name)
    try:
        with os.fdopen(fd,"wb") as stream:
            with wave.open(stream,"wb") as writer:
                writer.setnchannels(channels);writer.setsampwidth(2);writer.setframerate(rate)
                writer.writeframes(pcm)
            stream.flush();os.fsync(stream.fileno())
        with wave.open(str(tmp),"rb") as reader:
            if (reader.getnchannels(),reader.getsampwidth(),reader.getframerate(),reader.getnframes(),reader.getcomptype())!=(channels,2,rate,frames,"NONE"):
                raise ValueError("WAV header mismatch")
            if reader.readframes(frames)!=pcm or reader.readframes(1):
                raise ValueError("WAV re-read mismatch")
        # Hard-link creation fails if the destination already exists.
        # No replacement/move fallback that could overwrite another file.
        os.link(tmp,output)
    finally:
        tmp.unlink()
    return {"sample_rate":rate,"channels":channels,"frames":frames,
            "pcm_sha256":hashlib.sha256(pcm).hexdigest()}


def compile_wav(root,contract,output):
    if os.path.lexists(output):
        raise FileExistsError("destination exists")
    rate,channels,_packets,counts,pcm=decode_roster(root,contract)
    if len(pcm)//(2*channels)!=sum(counts):
        raise ValueError("approved timeline mismatch")
    result=publish_pcm(output,rate,channels,pcm)
    boundary=0;segments=[]
    for ordinal,count in enumerate(counts):
        segments.append({"ordinal":ordinal,"start_frame":boundary,"end_frame_exclusive":boundary+count})
        boundary+=count
    return {"scope":"approved_independently_decoded_mp3_to_pcm_wav",
            **result,"segment_intervals":segments}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path);p.add_argument("contract",type=Path)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--require-contract-sha256",required=True);a=p.parse_args()
    try:
        raw=read_bounded(a.contract)
        if hashlib.sha256(raw).hexdigest()!=a.require_contract_sha256:raise ValueError("contract pin")
        result=compile_wav(a.root,json.loads(raw,object_pairs_hook=unique),a.out)
    except (ValueError,OSError,TypeError,KeyError,subprocess.SubprocessError,RecursionError,wave.Error):
        p.exit(2,"MP3 PCM publication unavailable; no overwrite attempted\n")
    print(json.dumps(result,sort_keys=True));return 0


if __name__=="__main__":raise SystemExit(main())
