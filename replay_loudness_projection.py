"""Native FFmpeg comparison of a calibration tone under three declared layouts."""
import json
import math
import struct
import subprocess
from loudness_projection import measure

RATE=48000


def fixtures():
    # Measurement signal, not source music: fixed 997 Hz tone.
    samples=[round(6000*math.sin(2*math.pi*997*i/RATE)) for i in range(RATE*4)]
    mono=struct.pack(f"<{len(samples)}h",*samples)
    stereo=b"".join(struct.pack("<hh",x,x) for x in samples)
    return mono,stereo


def replay():
    mono,stereo=fixtures()
    one=measure(mono,RATE,1,"single")
    dual=measure(mono,RATE,1,"dual")
    two=measure(stereo,RATE,2,"single")
    return {"ffmpeg":subprocess.check_output(["ffmpeg","-version"],text=True).splitlines()[0],
            "mono_single":one,"mono_dual":dual,"stereo_duplicated":two,
            "per_channel_pcm_matches":stereo[::4]==mono[::2] and stereo[1::4]==mono[1::2]
            and stereo[2::4]==mono[::2] and stereo[3::4]==mono[1::2]}


if __name__=="__main__":print(json.dumps(replay(),indent=2))
