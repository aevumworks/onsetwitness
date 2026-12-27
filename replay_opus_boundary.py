"""FFmpeg native replay: same Opus packets but different decoded sample interval."""
import json
from pathlib import Path
import random
import struct
import tempfile
import wave
from opus_boundary_receipt import command, compare, observe, pages, ogg_crc

def variant(base, destination, skip_delta=0, granule_delta=0):
    pp = pages(base.read_bytes())
    first = pp[0]
    head = 27+first[26]
    struct.pack_into("<H",first,head+10,struct.unpack_from("<H",first,head+10)[0]+skip_delta)
    struct.pack_into("<Q",pp[-1],6,struct.unpack_from("<Q",pp[-1],6)[0]+granule_delta)
    for page in pp:
        page[22:26] = b"\0"*4
        struct.pack_into("<I",page,22,ogg_crc(page))
    destination.write_bytes(b"".join(pp))

def replay():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        source, approved = root/"noise.wav", root/"approved.ogg"
        rng = random.Random(7)
        with wave.open(str(source),"wb") as w:
            w.setparams((1,2,48000,0,"NONE","not compressed"))
            w.writeframes(struct.pack("<48000h",*[rng.randint(-10000,10000) for _ in range(48000)]))
        command("ffmpeg","-v","error","-nostdin","-i",source,"-c:a","libopus","-b:a","64k",
                "-frame_duration","20",approved)
        original = approved.read_bytes()
        a, ap, pcm = observe(approved)
        result = {}
        for name,s,g in (("copy",0,0),("head",480,0),("tail",0,-240),("same_length_shift",480,480)):
            dst = root/(name+".ogg")
            variant(approved,dst,s,g)
            b,bp,decoded = observe(dst)
            receipt=compare(approved,dst)
            assert receipt["matches"] == (name=="copy")
            assert receipt["packet_payloads_match"] == (ap==bp)
            assert receipt["decoded_pcm_matches"] == (pcm==decoded)
            result[name] = {
                "pre_skip":b["pre_skip"],"final_granule":b["final_granule"],
                "decoded_samples":b["decoded_samples"],"packet_count":b["packet_count"],
                "packet_payloads_match":ap==bp,"pcm_matches":decoded==pcm,
                "expected_common_interval_matches":(
                    decoded==pcm if name=="copy" else decoded==pcm[960:] if name=="head" else
                    decoded==pcm[:-480] if name=="tail" else decoded[:-960]==pcm[960:]),
                "same_sample_count":b["decoded_samples"]==a["decoded_samples"],
            }
        assert approved.read_bytes()==original
        return {"ffmpeg":command("ffmpeg","-version").decode().splitlines()[0],
                "reference":{k:a[k] for k in ("pre_skip","final_granule","decoded_samples","packet_count")},
                "cases":result,"approved_unchanged":True}

if __name__=="__main__":
    print(json.dumps(replay(),indent=2))
