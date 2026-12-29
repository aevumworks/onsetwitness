# Ordered MP3 packets are not a gapless PCM timeline

A voice system may independently encode each short segment and then copy
the compressed frames into one file. Even an exact ordered packet
inventory does not establish that independent segment delay/padding
semantics survived the join.

Native FFmpeg/ffprobe 7.1.6 with libmp3lame: three fictional **diagnostic
impulse-and-silence** mono WAV fixtures at 24 kHz contain 2400, 3600 and
4800 samples. Each was separately encoded as MP3 and independently
decoded to the same sample count. The concat demuxer, followed by
`-c copy` into one MP3, retained all 27 compressed packet payload hashes
in order. The assembled file decoded to 14,016 samples instead of
10,800: 3,216 extra samples (134 ms).

The first high-amplitude marker onset was 197 in both decodes. The
second and third were delayed by 1,632 and 3,216 samples (68 ms and 134 ms)
relative to independent segment decoding followed by PCM concatenation.
This is a controlled non-musical measurement, not a speech quality
claim or a statement about every encoder or player.

## Review a trusted local delivery

Independently approve an ordered source roster with exact source digests:

```json
{"schema":"onsetwitness.mp3-join.v1","segments":[
  {"path":"clip0.mp3","sha256":"SOURCE_DIGEST_0"},
  {"path":"clip1.mp3","sha256":"SOURCE_DIGEST_1"}
]}
```

```sh
python -B mp3_join_receipt.py source-folder approved.json joined.mp3 \
  --require-contract-sha256 APPROVED_CONTRACT_DIGEST
```

The tool checks literal native mono/stereo MP3 sample format, exact
ordered ffprobe packet payload hashes, total frames, and exact FFmpeg
S16LE PCM concatenation of individually decoded approved sources.
It reports packet match separately from decoded PCM and frame delta.
Both packet and PCM comparisons must pass this **strict stream-copy
receipt**. It is not a perceptual matcher, audio-repair routine, encoder
benchmark or claim that a re-encoded file is bad merely because its
packets differ. Source filenames, audio, and decoded content are not
included in the result. A single unchanged segment is a positive
control. No audio source is modified.

Use small trusted local files (aggregate 16 MiB, maximum 60 seconds
native decoded samples). Exit 0 strict match, 1 mismatch, 2 unavailable
or unsupported evidence. If concatenating voice, decode each approved
segment separately and preserve its actual intended frame interval
before joining PCM; if a final lossy encode is needed, independently
verify the resulting timing instead of expecting identical MP3 packets.

```sh
python -B -m unittest test_mp3_join_receipt -v
```

## Construct the intended PCM timeline instead of copying MP3 packets

For workflows with access to the independently approved source segments,
the same pinned roster can be used to produce a new exact literal PCM
WAV rather than attempting gapless compressed-frame joining:

```sh
python -B mp3_join_to_wav.py source-folder approved.json \
  --out joined.wav --require-contract-sha256 APPROVED_CONTRACT_DIGEST
```

The compiler decodes each original segment separately with the same
native FFmpeg decoder, preserves order and exact sample frame interval,
and concatenates the resulting S16LE bytes. It does not resample,
normalize, mix or perform a second lossy encode. Both packet-join receipt
and compiler use the same independently pinned segment roster validation.
Before publication the new WAV header and every sample byte are read
back. The returned receipt includes the native sample rate, channels,
frame count, SHA-256 of decoded PCM, and each source segment's
half-open frame interval. Source files are unchanged.

The native three-segment fixture now yields exactly 10,800 frames
(0–2400, 2400–6000, 6000–10800), with identical PCM to separately
decoded reference segments as confirmed by a second FFmpeg decode of
the output WAV. No 134 ms accumulation. This is a file-based bounded
compiler, not a real-time scheduling or playback guarantee.

Publication uses an independently validated sibling temporary file and
exclusive hard-link creation. If output appears while preparing the WAV,
or the filesystem does not support hard links, it refuses rather than
overwriting. Use a trusted local filesystem and new .wav output path.
No implicit replacement/fallback is attempted. Status 0 means published,
2 means unavailable; if the process or filesystem fails after exclusive
publication, inspect the output before retrying.

```sh
python -B -m unittest test_mp3_join_receipt test_mp3_join_to_wav -v
```
