"""Compare stored WAV loop declarations to libsndfile's independent instrument view."""
import argparse
import ctypes as C
import ctypes.util
import json
import os
from pathlib import Path
import sys

from wave_loop_receipt import inspect

# Public libsndfile 1.2.2 sndfile.h: SF_INFO, SF_INSTRUMENT,
# SFC_GET_INSTRUMENT, SFM_READ, SF_LOOP_*.
class SFInfo(C.Structure):
    _fields_=[("frames",C.c_int64),("samplerate",C.c_int),("channels",C.c_int),
              ("format",C.c_int),("sections",C.c_int),("seekable",C.c_int)]


class Loop(C.Structure):
    _fields_=[("mode",C.c_int),("start",C.c_uint32),("end",C.c_uint32),("count",C.c_uint32)]


class Instrument(C.Structure):
    _fields_=[("gain",C.c_int),("basenote",C.c_char),("detune",C.c_char),
              ("velocity_lo",C.c_char),("velocity_hi",C.c_char),
              ("key_lo",C.c_char),("key_hi",C.c_char),("loop_count",C.c_int),
              ("loops",Loop*16)]


def library():
    name=ctypes.util.find_library("sndfile")
    if not name:raise ValueError("libsndfile unavailable")
    lib=C.CDLL(name)
    lib.sf_open.argtypes=[C.c_char_p,C.c_int,C.POINTER(SFInfo)];lib.sf_open.restype=C.c_void_p
    lib.sf_close.argtypes=[C.c_void_p];lib.sf_close.restype=C.c_int
    lib.sf_command.argtypes=[C.c_void_p,C.c_int,C.c_void_p,C.c_int];lib.sf_command.restype=C.c_int
    lib.sf_version_string.argtypes=[];lib.sf_version_string.restype=C.c_char_p
    return lib


def observe(path):
    lib=library();info=SFInfo();instrument=Instrument()
    handle=lib.sf_open(os.fsencode(path),0x10,C.byref(info))
    if not handle:raise ValueError("native WAV open unavailable")
    try:
        status=lib.sf_command(handle,0x10D0,C.byref(instrument),C.sizeof(instrument))
        if status not in (0,1) or not 0<=instrument.loop_count<=16:
            raise ValueError("unsupported native instrument result")
        if not status and instrument.loop_count:raise ValueError("inconsistent native result")
        modes={801:0,802:2,803:1}
        loops=[]
        for loop in instrument.loops[:instrument.loop_count if status else 0]:
            if loop.mode not in modes:raise ValueError("unsupported native loop mode")
            loops.append({"type":modes[loop.mode],"start_frame":int(loop.start),
                          "end_frame_exclusive":int(loop.end),"play_count":int(loop.count)})
        return {"native_version":lib.sf_version_string().decode("ascii"),"native_instrument":bool(status),
                "sample_frames":int(info.frames),"sample_rate":int(info.samplerate),
                "channels":int(info.channels),"loops":loops}
    finally:
        lib.sf_close(handle)


def review(path):
    raw=inspect(path)
    stored=raw["sampler"]["loops"] if raw["sampler"] else []
    if len(stored)>16:raise ValueError("native reader loop inventory cap")
    native=observe(Path(path).resolve())
    if inspect(path)["artifact_sha256"]!=raw["artifact_sha256"]:
        raise ValueError("source changed during review")
    # RIFF end is inclusive; libsndfile's API maps it to a half-open range.
    projected=[{"type":row["type"],"start_frame":row["start_frame"],
                "end_frame_exclusive":row["end_frame_inclusive"]+1,
                "play_count":row["play_count"]} for row in stored]
    same_frames=all(raw[k]==native[k] for k in ("sample_frames","sample_rate","channels"))
    return {"matches":same_frames and projected==native["loops"],
            "scope":"stored_vs_libsndfile_loop_projection","source_sha256":raw["artifact_sha256"],
            "stored_loop_view":projected,"native":native,"same_audio_geometry":same_frames}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("wav",type=Path);a=p.parse_args()
    try:r=review(a.wav)
    except (OSError,ValueError,UnicodeError):
        print("Native sampler projection unavailable",file=sys.stderr);return 2
    print(json.dumps(r,sort_keys=True));return int(not r["matches"])


if __name__=="__main__":raise SystemExit(main())
