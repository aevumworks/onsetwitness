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

## Export exact named mono stems

Use an independently prepared approval JSON with exactly two members:
`source_sha256` (the SHA-256 of the approved full WAV bytes) and
`roster` (the independently approved rate, frames, ordered roles and
per-role sample digests used above). Pin the approval's bytes independently.

    python -B wave_stem_pack.py produce source.wav approval.json stems.zip --approval-sha256 APPROVED_SHA
    python -B wave_stem_pack.py verify source.wav approval.json stems.zip --approval-sha256 APPROVED_SHA

Production needs FFmpeg; verification needs only Python 3.10+. The producer
stages a private copy of the approved input, explicitly maps every physical
channel index and reviews complete mono PCM16 bytes before publishing one
ZIP using an exclusive hard link on the same filesystem. An existing
destination is never overwritten. Filesystems without hard links fail
rather than falling back to replace. ZIP labels and the pinned manifest
bind the original speaker roles; a mono WAV's own layout does not preserve
the original speaker identity. The receiver must retain the independent
approval and original source to verify.

Native replay uses invented integer markers (not music). FFmpeg 7.1.6 and
pinned 7.0.2 each produce six packs (quad, 5.1, 7.1 at two frame counts):
36 exact stems per version, six label swaps and six omissions rejected,
six overwrite attempts refused. Reproduce:
`python -S -B wave_stem_native.py /path/to/ffmpeg`.
The bounded tool does not preserve every optional WAV metadata field,
claim perceptual equivalence, perform mixing, or guarantee crash durability.

### Download a no-install receiver trial

[Download the fixed 5.1 stem-delivery kit](examples/stem-delivery-kit.zip)
(26742 bytes, SHA-256 `aa77cb51f823c0f8e62af9df0e9accd8fe1acae1814f5df8faa192aec08faded`).
Extract and follow README.md. Four actual deliveries distinguish correct
stems, swapped front roles, missing LFE and altered manifest. Only one
passes. The included Python receiver runs without FFmpeg or extra packages.
The optional producer uses FFmpeg to regenerate a candidate, which the
same offline receiver reviews. The builder creates a fresh trial and may
produce different WAV metadata across FFmpeg versions.
