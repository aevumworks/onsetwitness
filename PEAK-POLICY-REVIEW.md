# A sample peak limit and a native reconstructed-peak estimate are not interchangeable

For PCM16 audio delivery, measuring the largest stored integer sample does
not establish the highest reconstructed signal. FFmpeg's loudnorm filter
also reports an input peak estimate. Compare the two explicitly rather
than assuming that sample-level headroom is sufficient.

## Actual local diagnostic

Synthetic four-second mono calibration signals, at 48 kHz PCM16, are
generated directly from repeating integer sample patterns. They are not
music or downloaded media. Each of the three patterns at a given
amplitude has exactly the same sample peak and frame count.

With actual FFmpeg 7.1.6 and a diagnostic cap of −1 dB:

| Integer peak | Stored sample peak | Native filter reported input peak (three patterns) |
| ---: | ---: | --- |
| 16,000 | −6.23 dBFS | −6.23, −2.62, −3.61 dBTP |
| 20,000 | −4.29 dBFS | −4.29, −0.68, −1.67 dBTP |
| 24,000 | −2.70 dBFS | −2.70, +0.91, −0.09 dBTP |
| 28,000 | −1.37 dBFS | −1.37, +2.24, +1.25 dBTP |

All 12 pass the stored sample cap; only seven pass both selected
measurements. The native input estimate can depend on interpolation/filter
behavior and signal edges. This is not an assertion of exact analog
reconstruction or another meter's result.

```sh
python -B replay_peak_policy.py
python -B peak_policy_review.py clip.wav --max-db -1 --mono-as single
python -B -m unittest test_peak_policy_review -v
```

The read-only command accepts the same bounded PCM16 WAV scope as
`loudness_projection.py`; it projects the selected native FFmpeg input
statistics and compares each measurement to an explicit caller-selected
dB cap. It reports the PCM digest and the separate verdicts. The native
JSON's peak is rounded; a 0.01 dB neighborhood of the cap is treated as
inconclusive rather than evidence of precision. Exit 0 means both
measurements pass, 1 means either clearly fails, 2 is unavailable or
inconclusive (unless another measurement clearly fails). Silence or
other unsupported/nonfinite measurements are unavailable.

[Local native observations](observed-peak-policy.json) preserve exact
reported values. Hosted tests replay the outcome classifications rather
than require identical last-decimal values on different FFmpeg builds.
This does not prescribe a gain, modify input, certify a true-peak meter
or mastering standard, or predict playback clipping.
