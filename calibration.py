"""Matched PCM controls for a window-power decision; no listening claims."""

import argparse
from collections import Counter
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
import struct
import wave

from onset import audit, dbfs, read_wav

RATE = 48_000
WINDOW = RATE * 20 // 1000
TRIM = RATE * 5 // 1000
THRESHOLD = Fraction(3, 100)


def fixtures():
    # Quarter cycle of round(3276*sin(pi*i/24)), frozen to avoid libm drift.
    # Two gains, both starting at a zero crossing; no samples are discarded.
    quarter = (0, 428, 848, 1254, 1638, 1994, 2316, 2599, 2837, 3027, 3164, 3248, 3276)
    half = quarter + quarter[-2:0:-1]
    cycle = half + tuple(-v for v in half)
    quiet = cycle * 20
    loud = tuple(8 * v for v in cycle) * 105
    return {"quiet_first": quiet + loud, "loud_first": loud + quiet}


def power(values):
    """Direct reference, independent of the rolling-window implementation."""
    return Fraction(sum(v * v for v in values), len(values) * 32768**2)


def save_wav(path, raw):
    with path.open("xb") as stream, wave.open(stream, "wb") as wav:
        wav.setparams((1, 2, RATE, 0, "NONE", "not compressed"))
        wav.writeframes(raw)
    rate, samples = read_wav(path)
    if rate != RATE or struct.pack(f"<{len(samples)}h", *samples) != raw:
        raise ValueError(f"WAV round-trip mismatch: {path}")


def calibrate(wav_dir=None):
    clips = fixtures()
    quiet, loud = clips["quiet_first"], clips["loud_first"]
    if len(quiet) != RATE // 8 or Counter(quiet) != Counter(loud):
        raise ValueError("expected equal 125 ms sample multisets")
    if power(loud[:WINDOW]) != 64 * power(quiet[:WINDOW]):
        raise ValueError("expected 64:1 nominal window power")
    expected = {"quiet_first": "alignment_sensitive", "loud_first": "all_at_or_above"}
    result = {
        "sample_rate": RATE, "sample_count": len(quiet), "window_samples": WINDOW,
        "start_range_inclusive": [0, TRIM], "threshold_power": THRESHOLD,
        "same_sample_multiset": True, "shared_peak_abs_pcm16": max(map(abs, quiet)),
        "shared_full_power": power(quiet), "nominal_power_ratio_loud_to_quiet": 64,
        "clips": {},
    }
    if wav_dir is not None:
        wav_dir.mkdir(parents=True, exist_ok=True)
    for name, samples in clips.items():
        raw = struct.pack(f"<{len(samples)}h", *samples)
        direct = [power(samples[i:i + WINDOW]) for i in range(TRIM + 1)]
        lo, hi = min(direct), max(direct)
        actual = audit(samples, WINDOW, 0, TRIM, THRESHOLD)
        reference = {
            "min_power": lo, "max_power": hi,
            "min_start": direct.index(lo), "max_start": direct.index(hi),
            "classification": expected[name], "starts": len(direct),
        }
        if any(actual[k] != value for k, value in reference.items()):
            raise ValueError(f"calibration mismatch: {name}")
        if name == "quiet_first" and not direct[0] < THRESHOLD <= direct[-1]:
            raise ValueError("expected crossing between 0 and 5 ms")
        if name == "loud_first" and lo < THRESHOLD:
            raise ValueError("expected robust control")
        result["clips"][name] = {
            **actual, "pcm16le_sha256": sha256(raw).hexdigest(),
            "nominal_dbfs": dbfs(direct[0]), "trim_5ms_dbfs": dbfs(direct[-1]),
            "first_at_or_above_sample": next(i for i, p in enumerate(direct) if p >= THRESHOLD),
            "starts_below": sum(p < THRESHOLD for p in direct),
        }
        if wav_dir is not None:
            save_wav(wav_dir / f"{name}.wav", raw)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wav-dir", type=Path, help="write and re-read both WAVs; no overwrite")
    try:
        report = calibrate(parser.parse_args().wav_dir)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(report, default=str, sort_keys=True, indent=2))
