# Broadcast Wave first-sample origin receipt

In audio postproduction, audio data can be byte-identical yet start at
the wrong timeline position. The BWF specification
([EBU Tech 3285](https://tech.ebu.ch/publications/tech3285)) describes
the 64-bit time reference in samples. A missing BEXT declaration and an
explicit zero are different delivery evidence.

Using FFmpeg 7.1.6, three short synthetic clips at 48 and 96 kHz
with time references of 0, 1,234,567 and 4,294,967,305 samples were
copied through three routes. A separate standard-library WAV decoder
confirmed identical sample rate, channels, count and PCM in all nine.

| Route | PCM identity | Origin identity |
| --- | --- | --- |
| Default stream copy | 3/3 | 0/3 (BEXT absent) |
| Copy with BEXT enabled | 3/3 | 3/3 |
| Copy with BEXT and explicitly shifted origin | 3/3 | 0/3 (one sample later) |

See the [actual native receipt](observed-bwf-origin.json).
This is a delivery distinction, not an assertion that default FFmpeg
copy is broken. A consumer must specify which declarations matter.

```sh
python -S -B wave_bwf_origin_receipt.py approved.wav delivered.wav --require-approved-sha256 APPROVED_DIGEST
```

Exit 0 means PCM content and same-rate explicit origin match, 1 means
difference, 2 means unavailable. Reference pin must come from independently
approved source. This bounded, read-only tool accepts ordinary RIFF mono/stereo
PCM16 or exact 16-valid-bit extensible PCM16, BEXT versions 0–2.
It compares the literal unsigned sample reference, not day/date, clock
accuracy, other BEXT fields, channel roles, or resampled timeline alignment.
RF64, segmented waveforms, duplicate selected chunks and incomplete
files are outside scope. It does not modify or play audio.

Native replay (Python 3.12+, FFmpeg):
```sh
python -B replay_bwf_origin.py
python -B -m unittest test_wave_bwf_origin_receipt -v
```
