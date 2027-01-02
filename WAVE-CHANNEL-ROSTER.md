# Exact channel-to-speaker sample identity in multichannel WAV

Microsoft documents the [WAVEFORMATEXTENSIBLE channel mask](https://learn.microsoft.com/en-us/windows/win32/api/mmreg/ns-mmreg-waveformatextensible):
the set bits specify speaker roles in increasing bit order. A raw PCM
byte match alone does not establish those roles. Likewise an unordered
set of channel digests does not establish how the samples are assigned.

Native FFmpeg 7.1.6 and the imageio-ffmpeg 7.0.2 binary each exported 18
actual PCM16 WAV files from invented diagnostic integers (no recorded
audio or music). Three ordinary layouts (quad, 5.1, 7.1), two frame counts,
and three modes (correct, same stream with a different declared role
mask, or swapped front channels using an explicit FFmpeg pan mapping).
Across both binaries, the 12 correct files pass. All 12 relabeled files
have identical interleaved PCM bytes but wrong roles; all 12 swapped
files preserve the unordered channel digests but have wrong per-role
samples. All 24 incorrect deliveries are independently refused. This is
a format and explicit conversion-policy control, not a claim of an FFmpeg
defect.

[7.1.6 observations](wave-channel-716-observed.json) and
[7.0.2 observations](wave-channel-702-observed.json).

The independent stdlib checker accepts only bounded static little-endian
RIFF/WAVE_FORMAT_EXTENSIBLE PCM16, explicit nonzero speaker masks and
matching channel counts, sample rate, frame count and per-role digests.
The approved JSON contains rate, frames, ordered roles and role_sha256
mapping from independent original channel samples (little-endian signed
PCM16, not hashes computed from the delivered artifact). It refuses
unsupported formats rather than guessing speaker roles.

```sh
python -S wave_channel_roster.py delivery.wav approved.json --approval-sha256 APPROVED_DIGEST
python -S -m unittest test_wave_channel_roster
python -S wave_channel_native.py /path/to/ffmpeg
```

Exit 0 accepts; 1 differs; 2 refuses unsupported or unavailable evidence.
This is not audio rendering, subjective quality, loudness, acoustic
speaker calibration, or support for general WAV metadata/other codecs.
