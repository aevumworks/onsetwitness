"""Actual FFmpeg AAC stream-copy roundtrip on a synthetic isolated impulse."""
import json
from pathlib import Path
import struct
import subprocess
from tempfile import TemporaryDirectory
import wave


def command(tool, *args):
    return subprocess.run([tool, *map(str, args)], check=True, capture_output=True,
                          timeout=30).stdout


def replay():
    version = command("ffmpeg", "-version").decode().splitlines()[0]
    with TemporaryDirectory() as td:
        root = Path(td)
        source = root / "impulse.wav"
        original, adts, roundtrip = (root / name for name in
                                     ("original.m4a", "transport.aac", "roundtrip.m4a"))
        samples = [0] * 8192
        samples[2048] = 24000
        with wave.open(str(source), "wb") as stream:
            stream.setparams((1, 2, 48000, 0, "NONE", "not compressed"))
            stream.writeframes(struct.pack("<8192h", *samples))

        def ffmpeg(*args):
            return command("ffmpeg", "-v", "error", "-nostdin", *args)

        ffmpeg("-i", source, "-c:a", "aac", "-b:a", "128k", original)
        ffmpeg("-i", original, "-c:a", "copy", "-f", "adts", adts)
        ffmpeg("-i", adts, "-c:a", "copy", "-bsf:a", "aac_adtstoasc", roundtrip)
        pcm, hashes, measurements = {}, {}, {}
        for path in (original, adts, roundtrip):
            raw = ffmpeg("-i", path, "-f", "s16le", "-c:a", "pcm_s16le", "-")
            values = struct.unpack(f"<{len(raw)//2}h", raw)
            packets = json.loads(command("ffprobe", "-v", "error", "-show_packets",
                                         "-show_data_hash", "sha256", "-of", "json", path))["packets"]
            skip = next((x["skip_samples"] for x in packets[0].get("side_data_list", [])
                         if x["side_data_type"] == "Skip Samples"), 0)
            pcm[path.name] = raw
            hashes[path.name] = [x["data_hash"] for x in packets]
            measurements[path.name] = {
                "packets": len(packets), "first_packet_skip_samples": skip,
                "decoded_samples": len(values),
                "peak_sample": max(range(len(values)), key=lambda i: abs(values[i])),
            }
        skip = measurements[original.name]["first_packet_skip_samples"]
        return {
            "ffmpeg": version, "sample_rate": 48000,
            "synthetic_impulse_sample": 2048, "streams": measurements,
            "m4a_packet_payloads_identical": hashes[original.name] == hashes[roundtrip.name],
            "pcm_identical_after_original_skip": pcm[original.name] == pcm[roundtrip.name][2*skip:],
            "adts_and_roundtrip_pcm_identical": pcm[adts.name] == pcm[roundtrip.name],
        }


if __name__ == "__main__":
    print(json.dumps(replay(), indent=2))
