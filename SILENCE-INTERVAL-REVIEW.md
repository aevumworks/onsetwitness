# Silence metadata is not necessarily the complete interval roster

In a batch voice-segmentation pipeline, accepting only FFmpeg frame
metadata can silently omit intervals even when decoded PCM and the
detector log are unchanged. The [FFmpeg silencedetect documentation](https://ffmpeg.org/ffmpeg-filters.html#silencedetect)
describes timestamped metadata on frames.

Our original, nonmusical mono PCM16 calibration alternates 80 frames of
zero and 80 frames of constant 1000 at 8 kHz. Minimum detection duration
is 40 frames; a second fixture adds 80 zero frames at EOF. Repacketizing
with padding disabled preserves the PCM. FFmpeg 7.1.6 detects the
following event counts:

| Packet frames | Closed: log start/end | Closed: metadata | EOF: log start/end | EOF: metadata |
|---:|---:|---:|---:|---:|
| 16 | 5/5 | 5/5 | 6/6 | 6/5 |
| 80 | 5/5 | 5/5 | 6/6 | 6/5 |
| 160 | 5/5 | 5/5 | 6/6 | 6/5 |
| 320 | 5/5 | 3/3 | 6/6 | 3/3 |
| 800 | 5/5 | 1/1 | 6/6 | 2/1 |
| 1024 | 5/5 | 1/1 | 6/6 | 1/1 |

All 12 detector-log boundary sequences match an independent sample
oracle, but only 3/12 frame metadata sequences do. A terminal interval
may also lack an end metadata event. Preserve a trusted interval
roster when qualifying the adapter; do not infer completion from
successful process exit or paired event counts alone.

```sh
python -B -m unittest test_silence_interval_receipt
python -B replay_silence_intervals.py
```

The reference is intentionally narrow: exact zero/nonzero diagnostics
with explicit amplitude separation, integer sample clock, no speech
classification, audio editing, multichannel policy or lossy timestamps.
The pure `review` function compares independently approved half-open
interval boundaries against the actual event inventories and reports
missing/unexpected multiplicity and exact order separately.
