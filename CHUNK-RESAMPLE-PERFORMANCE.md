# Compare PCM16 ordinal evidence without iterating equal blocks

The continuous-vs-reset resampling receipt first compares equal-length
PCM output in 4,096-sample blocks. Byte-identical blocks contribute zero
difference count, zero maximum difference and no out-of-seam deviations.
For unequal blocks it compares every signed little-endian PCM16 sample
at its original absolute index. Cut positions and the +/-64 sample
classification are unchanged; unequal-length outputs still have no
ordinal comparison. This does not modify either audio stream.

A synthetic non-musical comparison workload had 1,920,000 zero PCM16
samples split into 40 x 48,000-sample fragments. The receiver output was
identical, had one changed sample (+1234) every 4,001 samples, or every
sample was +1234. Resampling was replaced by the predetermined output
bytes for this timing experiment, so it measures the comparison phase
and mocked orchestration, **not FFmpeg performance**. The complete
old/new reports agreed in all three cases.

| Case | Previous median | Block-skip median |
| --- | ---: | ---: |
| Identical | 0.605 s | 0.0175 s |
| Sparse (480 changes) | 0.628 s | 0.302 s |
| Dense | 2.636 s | 2.592 s |

Three local Python 3.12 runs per mode; this is not a universal speed
guarantee. The independent direct PCM reference covers 120 combinations
of block boundaries, changes and aligned/unaligned cuts, including signed
int16 extrema. The actual FFmpeg synthetic controls and read-only WAV CLI
remain required in native CI.

```sh
python -B -m unittest test_chunk_resample_review -v
python -B verify_tests.py
```

### Boundary-count receipt under persistent mismatch

The separate count-only rational clock receipt retains the first sixteen
discrepancy details and the exact total mismatch count. It no longer
constructs a dictionary per additional discrepancy solely to discard it
at report time. All observations, including late invalid rows, are still
validated.

A 100,000-block synthetic 24 kHz to 44.1 kHz clock (2,400 source
frames each, expected 4,410 decoded frames each) receives one frame
less at ordinal 1 and one frame more at the final ordinal. Compared
with `6248027`, both full reports are identical: 99,998 mismatched
boundaries, final delta zero, first 16 details preserved. Local Python
3.12 tracemalloc peak during reconciliation (inputs already allocated)
was 28,394,212 bytes before and 2,056 bytes after. This is extra Python
allocation, not total application memory or audio processing performance.

```sh
python -B -m unittest test_rational_frame_clock test_browser_decode_clock
```
