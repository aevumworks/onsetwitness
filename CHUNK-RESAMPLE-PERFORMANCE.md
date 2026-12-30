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
