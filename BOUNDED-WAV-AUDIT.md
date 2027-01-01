# Audit the selected onset window without loading an entire recording

For a short onset interval in a long recording, the standard
`onset.py` command now opens the existing mono PCM16 RIFF WAV,
validates the complete chunk extent and declared format, and reads only
the relevant sample range from earliest possible start to the end of the
latest possible window. The output schema and exact rational energies
are unchanged. The returned witnesses remain absolute original sample
indices; ties continue to choose the first sample position. The existing
`read_wav` and `audit` Python functions remain available.

```sh
python -B onset.py audio.wav --window-samples 960 --start-min 1000123 --start-max 1000363 --threshold-power 1/1000
```

This still requires supported mono PCM16, validates the RIFF chunk
inventory, rejects out-of-range positions and checks the total declared
data extent before reading the selected samples. Read-only file-stat
checks are best effort, not an atomic snapshot of a concurrently changing
file. A range spanning the entire input may still use whole-input memory.
The existing 8,000,000-frame bound is unchanged.

## Local actual PCM benchmark

```sh
python -S -B benchmark_bounded_wav_audit.py
python -S -B -m unittest test_bounded_wav_audit
```

Two million synthetic PCM samples in a native WAV; 241 possible starts
with 960-sample windows require only 1,200 input samples. Whole-input
and bounded-read results are exactly equal, including absolute witnesses,
normalized power fractions, classification and threshold.

| Local Python measurement | Whole input | Selected extent |
|---|---:|---:|
| Additional peak tracemalloc allocation | 52,617,823 bytes | 41,439 bytes |
| One measured pass | 0.422646 s | 0.000457 s |

The measured additional allocation drops approximately 99.92%; a single
pass with this deliberately narrow window is approximately 925× faster.
This measures Python read/audit work, not file creation, total process RSS,
media decoding or a guarantee for arbitrary selected ranges.

[Recorded result](bounded-wav-audit-observed.json). Actual WAV tests compare
with the original read-all path across seeded sample ranges and thresholds,
check tie/invalid extent behavior and verify the command's unchanged output
and source bytes. No existing media or music is used by the trial.
