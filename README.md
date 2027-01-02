# OnsetWitness

[Bounded voice clock receipt](BOUNDED-VOICE-CLOCK.md): distinguish provably early, at-or-after and ambiguous receiver markers across approved clock bounds.

[Raw PCM wrapper](RAW-PCM-WRAP.md): exact declared integer samples, complete frames and independent WAVE readback.

[![Verify audio receipts](https://github.com/aevumworks/onsetwitness/actions/workflows/test.yml/badge.svg)](https://github.com/aevumworks/onsetwitness/actions/workflows/test.yml)

**Two clips can contain exactly the same samples and have the same peak and
RMS, yet start at very different levels. A few milliseconds of alignment
uncertainty can even change the verdict.**

OnsetWitness is an offline checker for one annotated onset window.
Given a range of plausible start samples and a window length, it reports
the exact minimum and maximum normalized mean-square energy, witnesses
for both, and whether the conclusion changes within that range. It does
not guess the note onset.

[Selected-agent streaming marker receipt](VOICE-STREAM-MARKER-RECEIPT.md): distinguish early answer audio from progress, wrong-agent playback and post-cancel output in 12 real synthetic WAV controls and [six actual native offline render scenarios](VOICE-STREAM-MARKER-RECEIPT.md#native-chromium-offline-renderer-witness).

[Named multi-agent voice-stage receipt](VOICE-STAGE-RECEIPT.md#review-multiple-independently-selected-answers): one recorder pass for several approved answer identities, separating finalization, progress, synthesis and render evidence.

[Selected media audio track receipt](AUDIO-TRACK-RECEIPT.md): equal decoded duration can hide the wrong audio track. Explicitly pin the selected stream before audio analysis.

[Bounded onset WAV audit](BOUNDED-WAV-AUDIT.md): short intervals in long recordings no longer require whole-input PCM allocation.
## Run an offline example

From this checkout with Python 3.10+ (no packages or downloads):

```sh
python3 -B calibration.py --wav-dir demo-wav
python3 -B onset.py demo-wav/quiet_first.wav --window-samples 960 --start-min 0 --start-max 240 --threshold-power 3/100
```

The first command generates two synthetic WAVs. Choose a fresh output
directory when regenerating: it will not overwrite existing WAVs.
On Windows, use `py -3` if `python3` is not available.

Expect `classification: alignment_sensitive` and `starts: 241`: the
minimum is about −23.01 dBFS and the maximum about −10.77 dBFS. Set
`--start-max 0` to measure only the first position (`all_below`). Or
run the original command on `demo-wav/loud_first.wav` for a control
that is `all_at_or_above` at every allowed start.

For your own clip, replace the WAV path and choose the intended start
range and window in samples. Input must be mono, uncompressed PCM16
WAV (up to 8,000,000 frames); no conversion is performed. At 48 kHz,
960 samples is 20 ms and 240 samples is 5 ms. Recalculate for other
rates. `3/100` is a normalized mean-square power threshold, not dBFS
or an amplitude threshold. This demo threshold is not a standard
or a perceptual cutoff.

To reproduce the tests and compare the calibration with its baseline:

```sh
python3 -B -m unittest -q
python3 -B calibration.py | diff -u observed-calibration.json -
```

## Measurement contract

- Input WAV is mono, uncompressed PCM16. Use an explicit origin, sample
  rate, entire window length and signed integer samples; no resampling,
  padding, normalization, clipping repair, or format guessing.
- A window covers `[start,start+length)`. The start range is inclusive.
  Starts outside the input are invalid; silently shortening windows
  changes the measurement.
- Power is exact `sum(sample²)/(length×32768²)`; displayed dBFS is
  `10 log10(power)` (zero has no finite dBFS). A full-scale sine is
  approximately −3 dBFS in this convention, with no sine-reference
  adjustment. Classify using the exact power threshold, not rounded dB.
- All-at-or-above and all-below are definite only under the supplied
  bounds. When thresholds split the allowed positions, the result is
  alignment-sensitive. Threshold equality is on the at-or-above side.
- The Python API can compare two aligned clips under explicitly
  **shared offsets** or **independent offsets**. These assumptions
  differ. For one-sample windows on A=[8192,16384] and B=[16384,24576],
  shared offset yields B−A in [3/16,5/16], while independent offsets
  allow equality and a maximum difference of 1/2.

A rolling sum evaluates every allowed start without recomputing the
window. The exact repeatability is about digital energy and a declared
decision, not our ability to hear an attack. A breath, rest, softly
intended note or prior event can change the metric. This tool does not
replace perception tests, diagnose defects without a reference, identify
notes, measure loudness, or synchronize tracks. For comparison,
[mir_eval onset metrics](https://mir-eval.readthedocs.io/stable/api/onset.html)
evaluate the placement of onset events rather than this energy check.

## Controls and measured outside source

- The original 125 ms tone pair contains exactly the same PCM16 samples in
  a different order. Whole-clip RMS and peak match exactly; the nominal
  20 ms windows have a power ratio of **64**, about **18.06 dB**.
  Under an explicitly chosen power threshold of 3/100, the quiet-first clip
  fails at offset zero, but has both passing and failing windows when
  offsets 0…240 are allowed. The loud-first control passes every offset.
  An optional `python3 -B calibration.py --wav-dir NEW_DIRECTORY`
  generates these tones locally, without audio bundled in the repo.
- [observed-pairs.json](observed-pairs.json) includes a case where both ends
  of the allowed alignment range pass but the middle fails. A second
  case has a strictly positive B−A difference under shared offsets,
  yet can reverse under independent offsets; it is not enough to
  subtract one pair of same-direction extrema.
- A [CC0 VSCO2 Community Edition viola pizzicato recording](https://github.com/sgossner/VSCO-2-CE/blob/440300901dfe9275fd84e0b7763af1f8443ae62e/Strings/Viola%20Section/pizz/ViolaEns_pizz_B4_v1_rr1.wav)
  supplies an external PCM control. At 44.1 kHz, testing 441 starts around
  sample 441 with a 20 ms window gives −31.43 to −30.16 dBFS. This is
  below a stated 1/1000 power threshold throughout, but sensitive at
  the deliberately contrasting threshold 1/1250. Sample 441 is a
  **file-time origin**, not the ground-truth onset of this note. Decoding
  explicitly keeps the left channel and discards eight low-order bits
  to match PCM16. The [upstream license](https://github.com/sgossner/VSCO-2-CE/blob/440300901dfe9275fd84e0b7763af1f8443ae62e/LICENSE)
  is unchanged; the sample is not redistributed here.

```sh
curl -fL 'https://raw.githubusercontent.com/sgossner/VSCO-2-CE/440300901dfe9275fd84e0b7763af1f8443ae62e/Strings/Viola%20Section/pizz/ViolaEns_pizz_B4_v1_rr1.wav' -o viola.wav
python3 -B replay_viola.py viola.wav | diff -u observed-viola.json -
python3 -B witness_pairs.py | diff -u observed-pairs.json -
```

The motivation came from an upstream [Chimera short-note timing fix](https://github.com/jamesondh/chimera-vocal-synth/pull/129)
where the contribution thread reported same-gain whole-note RMS for a
second 125 ms note. Those values motivate an explicit scoring window;
they are not our synthetic onset numbers or a published experiment on
listener perception. We did not measure or republish those recordings.

## AAC stream-copy can retain payloads while changing the time origin

Before comparing a clipped or remuxed recording at the same sample
offset, verify whether decoder priming is still represented.
[FFmpeg packet side data](https://www.ffmpeg.org/doxygen/7.1/group__lavc__packet__side__data.html)
can carry an initial skip count. An optional offline replay creates
one invented impulse, encodes it once, and stream-copies the AAC
from M4A to ADTS and back to M4A:

```sh
python -B replay_aac_priming.py
```

Actual FFmpeg/ffprobe 7.1.6, mono 48 kHz, an impulse at sample 2048
of 8192 samples:

| Representation | AAC packets | Initial skip | Decoded samples | Peak sample index |
| --- | ---: | ---: | ---: | ---: |
| Original M4A | 9 | 1024 | 8192 | 2048 |
| ADTS transport | 9 | 0 | 9216 | 3072 |
| Round-trip M4A | 9 | 0 | 9216 | 3072 |

All nine AAC payload SHA-256 values match between the two M4A
files in order, despite the 1024-sample (about 21.33 ms) decoded
origin shift. The ADTS and round-trip decoded PCM are identical;
removing the first 1024 samples from the round-trip PCM yields
byte-identical PCM to the original *decoded* M4A. This does not
compare the lossy AAC result to the uncompressed source.

The replay uses temporary synthetic audio only and records no voice.
It does not imply all AAC streams have this priming count, every
container preserves the same metadata, or all players expose the
same presentation timeline. For onset measurements, prefer an
independently established sample origin, not a fixed 1024-sample trim
or payload equality alone. The optional integration test is pinned
to FFmpeg 7.1.6; the script can be run separately with other versions.

## A sample-peak-safe file can exceed full scale after resampling

The native [resampling replay](replay_resample_peaks.py) constructs two
one-second, mono 48 kHz int16 **nonmusical calibration signals**, each
repeating the four samples `[a,a,-a,-a]`. The same authored sample
pattern is measured at low and higher amplitude. FFmpeg 7.1.6 converts
to float, resamples at 192 kHz with its default resampler, and separately
writes float and 16-bit integer PCM. No source sample is at an integer
rail. Actual results:

| Source sample peak (normalized) | Float 4× oversampled peak | Float interior peak | Float samples outside ±1 | Converted int16 rail samples |
| ---: | ---: | ---: | ---: | ---: |
| 0.396729 | 0.601200 | 0.561060 | 0 | 0 |
| 0.799988 | 1.212297 | 1.131355 | 71,995 | 71,995 |

The higher-amplitude fixture exceeds full scale even after excluding
1,000 oversampled samples at each edge. All 71,995 float samples outside
±1 become integer rail values in the paired conversion; the low-level
control does not. The source sample peak alone cannot certify adequate
headroom for a later resampling/conversion stage. Separately, FFmpeg's
actual `ebur128=peak=true` summary reported about -4.4 and +1.7 dBFS
for these two test inputs. This experiment's explicit 4× float
resampling measurement is not a standards-conformance true-peak meter,
listening-quality measure or guarantee for other resamplers and settings.
The test signals are generated only in temporary local files; the source
bytes remain unchanged, and no commercial audio is used.

```sh
python replay_resample_peaks.py
python -m unittest test_resample_peaks -v
```

### Check a local WAV's headroom under the same explicit 4× resampling

```sh
python resample_headroom.py approved.wav
```

The read-only source command accepts a small mono signed PCM16 WAV
(8–48 kHz, at most 1,000,000 frames and 2 MiB). It first validates the
PCM with the existing reader, then passes those bytes to the installed
FFmpeg resampler via local pipes, retaining float output so integer
conversion cannot conceal excursions outside ±1. No audio file is
written and no audio or filename appears in the JSON report. It reports
source sample peak and rail count separately from the measured 4× float
peak, dBFS and number of resampled samples outside full scale.

Exit 1 means at least one measured float sample exceeds full scale;
0 means this particular resampling stayed at or below full scale; 2 means
this bounded measurement is unavailable. A source sample at an integer
rail alone is not proof of earlier clipping. A successful result is not
a compliance or true-peak certificate, or a guarantee for playback,
other resamplers, encoding, stereo/downmixing or later processing.
The actual command is tested with Chinese/space paths, silence, two
nonmusical calibration amplitudes, an unsupported stereo input and
unchanged source bytes.

## Equal stereo channel levels can disappear in mono

A local calibration compares two-channel PCM16 signals with exactly
equal nonzero sample-square sums per channel. The left signal is
fixed deterministic nonmusical noise; the right is identical,
opposite, or switches from identical to opposite halfway through.
The actual FFmpeg 7.1.6 `-ac 1` conversion and explicit equal-weight
`pan=mono|c0=0.5*c0+0.5*c1` both produced the following for 4,096
48 kHz authored frames:

| Right channel relation | Nonzero mono samples | Energy retained vs. mean channel energy |
| --- | ---: | ---: |
| Identical | 4096 | 1 |
| Opposite | 0 | 0 |
| Same first half, opposite second half | 2048 | 1/2 |

The last case retains half the total energy but the entire second block
is silent in mono. Equal stereo RMS is not evidence of mono compatibility.
This does not characterize speech, listening quality, microphone
alignment, all FFmpeg downmix policies, or all channel layouts.

The [read-only reviewer](mono_sum_review.py) computes the exact
rational ratio `sum((L+R)^2) / (2 * sum(L^2+R^2))` for a declared
equal-weight mix, globally and in nonoverlapping blocks. Specify
block length in frames and a minimum retained ratio:

```sh
python mono_sum_review.py stereo.wav --block-frames 960 --minimum-retained 1/4
python -m unittest test_mono_sum_review -v
```

At 48 kHz, 960 frames is 20 ms. The tool accepts trusted small stereo
uncompressed signed PCM16 WAV, up to one million frames. It returns
energy sums/ratios, counts of silent and below-threshold blocks,
and the first flagged block's start sample, not PCM or audio.
Exit 1 flags one or more non-silent stereo blocks below the declared
ratio; exit 0 means none; exit 2 means review unavailable. All-silent
stereo blocks are separate rather than a division by zero. The
threshold is a user-specified mathematical criterion, not a perceptual
or transcription threshold. Actual downstream mix coefficients and
processing may differ. It never modifies the source.

## Resetting a resampler at every audio chunk changes the result

For a local mono PCM16 WAV, compare one continuous FFmpeg resampling
with the same input split into chunks, each passed to a separate fresh
resampler and then concatenated:

```sh
python chunk_resample_review.py input.wav --chunk-samples 1470 --to-rate 48000
```

The read-only tool reports input/output sample counts, exact rational
cut positions versus accumulated output samples, and ordinal PCM
differences only when the two lengths agree. Exit 0 means byte-identical
PCM for this experiment, 1 means unequal, 2 means unavailable.
It does not assess audibility, waveform alignment after a length
difference, real streaming transport or speech quality. It is bounded
to at most 64 chunks and two million input/nominal output samples.

On actual FFmpeg 7.1.6 Linux, a deterministic bounded calibration
signal (not a recording or composition) at 44.1 kHz was resampled
to 48 kHz:

| Split policy | Continuous samples | Independent chunks joined | Result |
| --- | ---: | ---: | --- |
| One chunk (aligned control) | 32,000 | 32,000 | Exact PCM |
| 20 × 1,470 source samples | 32,000 | 32,000 | 467 differing ordinal samples |
| 20 × 1,001 source samples | 21,791 | 21,800 | Nine extra samples |

The 1,470-sample cuts are exactly on the target sample grid (1,600
output samples each). In the actual aligned replay the 467 differing
samples were within ±64 samples of the 19 internal boundaries; largest
absolute PCM16 delta was 1,786. Matching sample count therefore does not
prove matching filter history. The fractional-cut case also accumulates
rounding differences as resamplers are independently finalized.
These are particular resampler measurements, not a universal rounding
rule or an FFmpeg bug. Use continuous resampler state for contiguous
audio when it must match a continuous reference; verify actual output
rather than inserting blind fixed padding or trimming.

```sh
python -m unittest test_chunk_resample_review -v
```

### Resident-process control: transport chunks need not reset the filter

A separate native control keeps a single FFmpeg process open while an
application feeds the complete PCM16 byte stream in repeated writes to
its stdin. The writer closes stdin only after the final byte; it captures
the full final output and checks it against a one-shot continuous
resampling. No model or audio server is used.

```sh
python replay_resident_resampler.py
python -m unittest test_resident_resampler -v
```

On the same FFmpeg 7.1.6 Linux calibration:

| Source samples | Requested bytes per write | Input blocks | Output samples | Continuous PCM comparison |
| --- | ---: | ---: | ---: | --- |
| 29,400 | 2,940 | 20 | 32,000 | Exact |
| 29,400 | 2,941 | 20 | 32,000 | Exact |
| 29,400 | 257 | 229 | 32,000 | Exact |
| 20,020 | 2,002 | 20 | 21,791 | Exact |
| 20,020 | 2,003 | 20 | 21,791 | Exact |
| 20,020 | 257 | 156 | 21,791 | Exact |

Even the odd-byte write partitions, which split some PCM16 samples
across input blocks, preserve the final continuous output. Independent
resampler restarts on the matching source-sample cuts do not. The number
of application blocks is observed; it is not a count of OS read
boundaries or FFmpeg's internal frames. Pipes are byte streams and the
kernel may coalesce or split writes.

This is a finite offline pipe control, not an implementation of a
network voice protocol, a guarantee of streaming latency, or a test of
live playback, inter-agent mixing, backpressure, interruption or
reordering. A real streaming system must preserve track identity,
ordered bytes, partial sample framing and resampler lifecycle and must
separately measure those timing and concurrency properties.

## A duplicate RIFF data chunk can change the onset verdict by decoder

The input contract now rejects ambiguous RIFF/WAVE chunk inventories before
PCM decoding. This is separate from sample alignment: two native decoders
can choose different bytes even when the reported rate, sample count and
window are the same.

```sh
python -B -m unittest -v test_riff_extent
```

The replay constructs tiny, nonmusical, mono 48 kHz PCM16 files with
four zero samples or four samples of value 24000. On CPython 3.12.16
`wave` and FFmpeg 7.1.6:

| Synthetic RIFF layout | Python samples | FFmpeg samples |
| --- | --- | --- |
| One quiet data chunk | 4 zero | 4 zero |
| Quiet data then loud data inside RIFF | 4 zero | 4 × 24000 |
| Loud data then quiet data inside RIFF | 4 × 24000 | 4 zero |
| Quiet RIFF followed by a loud chunk outside declared extent | 4 zero | 4 × 24000 |

All controls were decoded successfully by the respective native decoders.
For the same four-sample window at offset zero and threshold power 1/10,
the three ambiguous controls reverse the classification. This is a
deliberately malformed or ambiguous fixture, not evidence that ordinary
single-data-chunk WAVs disagree or that either runtime has a general defect.

The checker requires exactly one `fmt ` and one `data` chunk, in that order,
the declared RIFF extent matching the file length, complete padded chunk
boundaries, and consistent mono PCM16 block alignment and byte rate.
Ordinary ancillary chunks (including padded odd-sized JUNK chunks) remain
allowed; incomplete, duplicate, inconsistent or trailing chunks fail
before measurement. The maximum frame count is unchanged and the chunk
inventory is bounded at 10,000 entries. The validation and native read use
the same open file on a quiet local source, not an atomic snapshot.
The optional native replay is calibrated to FFmpeg 7.1.6. No audio
recording, perception result, arbitrary WAVE format or recovery claim.

## Separate PCM energy from declared speaker role

A mono WAV may have a specific speaker role in its WAVE_FORMAT_EXTENSIBLE
channel mask. Four tiny synthetic PCM16 fixtures had identical samples
`[0, 16000, -16000, 0]`, rate 48 kHz, and identical onset power. Native
CPython 3.12.16 decoded all four identically. FFmpeg 7.1.6, however,
under this explicit named-channel routing policy,
`pan=stereo|FL=FL+FC|FR=FR+FC`, produced:

| Declared role | Left samples | Right samples |
| --- | --- | --- |
| Front left (FL) | Original | Zero |
| Front right (FR) | Zero | Original |
| Front center (FC) | Original | Original |
| Low frequency effects (LFE) | Zero | Zero |

This is a chosen routing policy, not a claim about default playback or
whether a listener hears the clip. The original PCM power calculation
remains correct. When an independent delivery contract specifies one of
these roles, check the declaration separately:

```sh
python3 wave_role_review.py delivery.wav --expected-role FL
python3 -m unittest test_wave_role_review -v
```

The checker is read-only: exit 0 matches the declared role, 1 differs,
2 cannot review the file. Ordinary PCM and a zero mask are reported as
`unspecified`, not assumed to be center. Only the four explicit single
speaker masks above and the zero mask are supported here; other masks,
non-PCM and unsupported extensible layouts are rejected. It does not
measure playback routing, change metadata, validate the intended speaker,
or compare audio payloads; use the separate PCM energy test and the
actual delivery pipeline for those questions. The native routing regression
requires FFmpeg and Python 3.12+; the declaration contract tests do not.

## A 16-bit container is not necessarily a full-width PCM16 declaration

The mono energy audit now also requires exactly 16 valid bits when the
format is WAVE_FORMAT_EXTENSIBLE: the integer PCM subtype, 40-byte
format payload and 22-byte extension must match. Ordinary integer PCM
with the existing 16-bit container layout remains supported.
A correctly authored 12-valid-bit signal is outside this full-width
audit's declared scope; rejecting it does not mean that file is invalid.

```sh
python -B -m unittest test_extensible_valid_bits -v
```

Actual native controls use identical four synthetic nonmusical signed
sample words `[0, 7, -7, 16]` at 48 kHz. CPython 3.12.16's ordinary
`wave` reader accepts all four header variants and returns the same raw
words. FFmpeg 7.1.6-0+deb13u1 decoded them as follows:

| Extensible valid bits | FFmpeg exit | Decoded PCM16 words | FFmpeg reported error |
| --- | ---: | --- | --- |
| 16 | 0 | 0, 7, −7, 16 | no |
| 12, nonzero low padding | 0 | 0, 7, −7, 16 | no |
| 0 | 0 | 0, 7, −7, 16 | no |
| 17, exceeds container | 0 | 1792, −7 | yes |

The malformed 17-bit declaration even caused the native FFmpeg probe to
report a 24-bit PCM codec, whereas the Python reader still returned four
16-bit words. The output count changed and FFmpeg's exit status alone
did not establish a clean decode. These malformed/inconsistent controls
are not proof that valid ordinary WAVs disagree. The stricter full-width
audit refuses the 12/0/17 declarations before reading sample words,
including a clean zero-padding 12-bit control, and still accepts the
valid 16-bit one. No repair, rescaling, playback, intended-signal claim
or broad WAV-conformance certification is implied.

## Identical WAV samples do not establish preserved editing markers

A one-second synthetic silent PCM16 mono WAV (8,000 samples at 8 kHz)
contains two RIFF `cue ` points, at samples 1,000 and 2,000, named
`Intro` and `Cut` by `LIST/adtl/labl` entries.
Native FFmpeg 7.1.6 reports them as two chapters at 125 ms and 250 ms.
A successful `ffmpeg -i source.wav -c copy copy.wav` produces exactly
the same PCM sample bytes (same SHA-256), but both cues and labels disappear;
native ffprobe reports no chapters in the copied WAV.
The [observed receipt](observed-wave-cue-loss.json) rejects the delivery.

```sh
python -B wave_cue_receipt.py approved.wav received.wav
python -B -m unittest test_wave_cue_receipt -v
```

Exit 0 requires identical PCM content, rate and declared cue ID/offset/label
mapping. Exit 1 indicates differences; exit 2 means a review is unavailable.
The native replay creates its own synthetic WAV; no external audio is needed.
The tests also distinguish a moved cue or changed label with identical PCM.

This intentionally narrow receipt accepts a complete conventional RIFF
mono PCM16 file of at most 32 MiB, with plain data-relative cue points
whose position equals sample offset and explicit NUL-terminated UTF-8
labels. It rejects ambiguous duplicate chunks/IDs, orphan labels,
out-of-range cue points, unsupported associated data, and RF64 or
extensible formats. This is an explicit marker/PCM receipt, not a general
WAV validator, DAW round-trip certificate, audio quality assessment, or
claim that every FFmpeg version discards every form of cue data.

## Faster exact alignment extrema

For one fixed window width every energy shares the same positive
denominator `width * 32768**2`. Compare rolling integer sums instead
of allocating one reduced fraction at every possible start; only
construct fractions for the two selected extrema. Shared-offset
differences use the same principle, including negative differences.
First-witness tie handling, input validation, exact threshold comparison
and the public streaming `powers()` API remain unchanged.

```sh
python -B benchmark_integer_extrema.py --frames 300000 --repeats 3
```

The benchmark creates deterministic signed-integer calibration arrays,
not recorded audio. It compares integer extrema against the exact
fraction-stream reference, requires equality for the entire reports,
and emits report hashes plus local timing medians. An observed direct
old-source versus new-source run on Python 3.12.16 used 299,744
candidate positions: one audit fell from 0.957 to 0.143 seconds, and
the shared-offset comparison from 1.891 to 0.284 seconds. Exact reports
agreed, including selected start positions. These are local
illustrative measurements, not a platform-independent speed guarantee.
The existing independent direct-sum reference and stream API tests
remain part of CI; timing thresholds are not.

## Continuous test verification

The [repository workflow](.github/workflows/test.yml) runs the
standard-library core checks on Linux and Windows with Python 3.10/3.12.
A separate Linux native job reports the installed FFmpeg and ffprobe
versions, runs the full test suite and requires the actual WAV
cue-loss replay and designated core tests to pass, rather than merely
reporting a successful suite with skipped tests. Other observations
explicitly calibrated to FFmpeg 7.1.6 may skip on different versions; the
test output preserves skip counts rather than reporting those as passes.

The [first hosted run](https://github.com/aevumworks/onsetwitness/actions/runs/51982495063)
passed all four core jobs (15 tests each, zero skips) and the Linux
native job (31 tests including two version-qualified skips). Its FFmpeg
8.0.1 also reproduced the cue-loss case and passed every designated test.
The original local FFmpeg 7.1.6 replay executed all 31 tests with zero skips.

```sh
python -B verify_tests.py
python -B verify_tests.py --native
```

The second command requires local FFmpeg and ffprobe. All test inputs
are synthetic (or already present in the project); no external audio or
model/API calls are needed.

## Loudness measurement depends on a mono playback projection

FFmpeg documents that its [loudnorm dual_mono option](https://ffmpeg.org/ffmpeg-filters.html#loudnorm)
compensates the measurement for mono intended to play as dual mono.
A native replay creates a four-second 997 Hz calibration tone at
48 kHz PCM16. The stereo control duplicates exactly the same samples
into both channels; the two mono measurements use identical PCM bytes.
Input sample peak 6,000 and duration 192,000 frames agree across all cases.

| Representation / measure assumption | Integrated input LUFS | Filter input peak dBTP |
| --- | ---: | ---: |
| Mono, single | −17.75 | −14.75 |
| Same mono, dual mono | −14.75 | −14.75 |
| Duplicated stereo | −14.75 | −14.75 |

Actual FFmpeg 7.1.6, input fields from loudnorm JSON, not its normalized
output. The 3.00 LU difference arises without a gain edit or changing
the mono bytes. The result does not establish how the actual device
routes or plays audio. Never apply the dual-mono assumption blindly.

```sh
python -B replay_loudness_projection.py
python -B loudness_projection.py "clip.wav" --mono-as single
python -B loudness_projection.py "clip.wav" --mono-as dual
python -B -m unittest test_loudness_projection -v
```

The read-only tool measures explicitly supplied trusted mono/stereo
uncompressed PCM16 WAV clips at 8–48 kHz, at least one second and
at most 1,000,000 frames. It sends validated raw samples to native FFmpeg;
the temporary filtered output is discarded and the input loudness
statistics, PCM digest and peak are reported. Stereo ignores the mono
option. Nonfinite gated stats (including the silence control) are
unavailable, exit 2; exit 0 means measurements available, not a
loudness target passed. This does not validate WAV speaker-layout
metadata, prescribe gain, certify standards conformance/true peak, or
assess actual playback or perceptual quality.
[Raw native observations](observed-loudness-projection.json).

[Sample and native peak policy review](PEAK-POLICY-REVIEW.md): all twelve diagnostic signals pass the same stored sample cap; five fail the native FFmpeg reported input peak cap despite identical integer peak within each group.

## Ogg Opus: equal packet hashes and equal duration can still shift audible samples

[Ogg Opus RFC 7845](https://www.rfc-editor.org/rfc/rfc7845.html) defines
pre-skip and the final granule position separately. The receipt checks both
alongside native FFprobe packet hashes and an FFmpeg native Opus decoder's
signed 16-bit PCM digest:

```sh
python -B opus_boundary_receipt.py approved.ogg received.ogg
```

This trusted local pilot supports one sequential Ogg logical stream, OpusHead
version 1 with mapping family zero (mono/stereo), bounded files (16 MiB, 60
seconds declared samples), CRC-checked pages, and native decoder sample count
consistent with its declared sample interval. Exit 0 means those specific
observations match, 1 means they differ, 2 means review was unavailable.
It does not establish independent decoder equivalence, perceptual equality,
container conformance, multi-stream/chained playback, or correctness of
the original encoder.

Reproduce four controlled variants from a single encoding of an invented
48,000-sample pseudo-random test signal:

```sh
python -B replay_opus_boundary.py
```

The observed real FFmpeg 7.1.6 / libopus encoding and native Opus decoding:

| Variant | Pre-skip | Final granule | Native samples | Same 51 packet payloads | Same PCM |
| --- | ---: | ---: | ---: | --- | --- |
| Copy | 312 | 48312 | 48000 | yes | yes |
| Head | 792 | 48312 | 47520 | yes | no |
| Tail | 312 | 48072 | 47760 | yes | no |
| Same length shift | 792 | 48792 | 48000 | yes | no |

The last case changes only two container boundary declarations and required
page CRCs; its first 47,520 decoded samples exactly equal the reference's
last 47,520 samples. It is intentionally constructed metadata, not a claim
a particular remuxer produces it. The source is unchanged. The
[retained observation](observed-opus-boundary.json) excludes test audio
payloads; the native CI regression compares actual relative outputs, not
a hard-coded digest from one encoder version.

### Gain declarations can change while packets and decoded PCM match

The Ogg Opus `OpusHead` output gain and optional `R128_TRACK_GAIN` /
`R128_ALBUM_GAIN` comments are distinct declarations. FFmpeg 7.1.6
stream copy of one invented diagnostic noise signal preserved packet
payloads, sample interval and exact decoded PCM even after adding
track +1536, track 0 or album -1536 (signed Q7.8 values). The existing
boundary receipt matched all three. The independent declaration
receipt rejects all three; an unchanged copy matches. A separately
constructed output-gain-only header change (-1536, corrected Ogg CRC)
kept audio packets identical but changed decoded PCM.

```sh
python -B opus_gain_receipt.py approved.ogg delivered.ogg
python -B -m unittest test_opus_gain_receipt -v
```

This checks literal declared gains (absence is distinct from zero),
not perceived loudness or a guarantee a player applies optional
normalization. It supports the bounded single-stream Opus scope above
and an ordinary single complete OpusTags packet on the second page.
Duplicate or malformed selected comments are refused. It reports
numeric declarations, exact decoder and packet comparison flags, no
private comment text. It uses bounded copies without modifying either
input. No player behavior, clipping or normalization claim beyond the
observed decoder is implied. Exit 0 matches, 1 differs, 2 unavailable.


## Nonfinite float WAV samples can disappear in a successful integer conversion

A floating-point recording or numeric audio pipeline may carry NaN,
positive infinity or negative infinity. Validate the original IEEE
sample categories before interpreting a converted integer waveform.
A valid frame count and a successful native encoder exit do not
establish that every original sample was finite.

[Float WAV receipt](float_wave_receipt.py) checks bounded little-endian
RIFF/WAVE with ordinary IEEE float or full-width extensible float
subtype, 32/64-bit samples, mono/stereo, 8–192 kHz. It classifies
the original sample **bits** without casting NaN payloads or
infinities into integer values. Counts include nonfinite categories,
finite samples beyond unity, signed negative zeros and subnormals;
first occurrence frame/channel positions are zero-based. No raw
sample values are emitted. The default rejects nonfinite input;
`--require-within-unity` optionally rejects finite values outside
±1, since float audio can legitimately contain headroom above unity.

Actual FFmpeg 7.1.6, an authored 11-sample nonmusical numeric
calibration fixture: the native float decode returns all original
categories (three nonfinite samples); converting to signed PCM16
also exits zero and yields all 11 frames. In the observed local
integer converter, the three nonfinite positions become zeros
and two finite out-of-unity positions saturate at the respective
integer rails. The source remains unchanged. Native conversion
behavior is version/platform-specific, not a claim that every
encoder uses the same replacement mapping.

```sh
python -B float_wave_receipt.py source.wav
python -B float_wave_receipt.py source.wav --require-within-unity
python -B -m unittest test_float_wave_receipt -v
```

Exit 0 means the original float sample categories pass the selected
policy, 1 means a measured category violates it, 2 means
unavailable/unsupported evidence. The checker requires a single
format and data chunk, complete frame extent and matching optional
four-byte fact count, and bounds the local input to 64 MiB.
It does not convert or repair audio, establish sample identity
between outputs, or implement true-peak/loudness/DAW clipping rules.

### A single original NaN can contaminate neighboring resampled frames

The optional [native float resampling receipt](float_resample_receipt.py)
uses the same validated float WAV source geometry, supplies raw samples
to FFmpeg's default resampler with explicitly selected rates and the
same number of channels, then inspects the complete returned float
frames. It reports observed per-channel nonfinite runs with half-open
frame indices; no samples are printed or saved.

Actual FFmpeg 7.1.6 numeric nonmusical fixture: 1,024 mono samples
of value 0.125, with just one NaN at source index 512. An otherwise
identical all-finite control preserves finite outputs at each rate.

| Source→target | Output frames | Nonfinite output samples | Output run |
| --- | ---: | ---: | --- |
| 48 kHz → 48 kHz | 1,024 | 1 | [512, 513) |
| 48 kHz → 44.1 kHz | 941 | 36 | [451, 487) |
| 48 kHz → 96 kHz | 2,048 | 64 | [992, 1056) |

A two-channel control with the NaN only in the left channel and
no channel remix gives 64 nonfinite left-channel sample positions
and zero right-channel nonfinite samples at 96 kHz.
A deliberately separate second-stage native conversion of each
already-resampled float payload to PCM16 succeeds and turns every
nonfinite position into an ordinary signed integer. In this local
raw-float pipe route those values were -32768, unlike the separate
WAV conversion example above that returned zero. The replacement
pattern is not guaranteed by either route; a later valid integer
waveform can hide the preceding contaminated neighborhood.

```sh
python -B float_resample_receipt.py original.wav --target-rate 96000
python -B -m unittest test_float_resample_receipt -v
```

The preflight rejects source **or** converted nonfinite samples
(exit 1), and returns 2 for unavailable native evidence.
It bounds both raw payloads to 16 MiB, prechecks a conservative
rate-expansion budget, and retains at most 256 nonfinite runs
per channel while still reporting total counts. The library
uses trusted local WAV samples; channel-mask and other WAV
container metadata are not preserved by the raw-pipe probe.
This is observed version-specific filter behavior, not an
estimated universal contamination radius, a repair method,
a clipping/loudness test, or a guarantee about another DAW's
filter or integer conversion.

## Equal WAV samples can still lose the authored loop

The original [Microsoft Multimedia Data Standards Update, 1994,
sampler chunk definition](https://www.mmsp.ece.mcgill.ca/Documents/AudioFormats/WAVE/Docs/RIFFNEW.pdf#page=17)
specifies sample-loop start/end (the end is included) and zero play count
for indefinite looping. A stream copy is not necessarily a copy of these
declarations.

The [native FFmpeg test](test_wave_loop_receipt.py) creates an original
nonmusical pulse fixture with 8,000 mono PCM16 frames and an authored
2,000-frame forward loop (start 1000, inclusive end 2999, count 0).
FFmpeg 7.1.6 successfully stream-copies the WAV. Both FFmpeg decoding and
Python's native Wave reader reproduce all 8,000 frames exactly, but the
received file no longer has the smpl chunk. Altered endpoint, start,
loop direction or play count likewise fail the independent receipt while
all PCM bytes remain identical.

```sh
python -B wave_loop_receipt.py approved.wav received.wav --require-approved-sha256 "$APPROVED_SHA256"
python -B -m unittest test_wave_loop_receipt -v
```

The [read-only command](wave_loop_receipt.py) separately checks exact
PCM, sample rate, channels, frame count and the supported sampler
declaration: loop IDs/order, inclusive endpoints, length, type, play count,
sample period and MIDI tuning metadata. It compares a separately approved
reference with at least one loop, and optionally checks its exact byte
hash before opening the candidate. Exit 0 matches, 1 differs, and 2
means unavailable. Scope: small complete ordinary RIFF/WAVE files,
simple mono or stereo PCM16, integer-position loop types 0/1/2,
no sampler-specific payload or SMPTE offset. Duplicate declarations,
invalid ranges and fractional loop positions are unavailable. This
checks stored declarations, not actual player looping, audible seam
quality, cue-label identity or every WAV extension.

### Confirm the independent reader's loop endpoint convention

An additional [native libsndfile receipt](wave_loop_sndfile_review.py)
reads the same authored WAV through libsndfile 1.2.2's public
[SFC_GET_INSTRUMENT API](https://github.com/libsndfile/libsndfile/blob/1.2.2/include/sndfile.h).
The [WAV reader implementation](https://github.com/libsndfile/libsndfile/blob/1.2.2/src/wav.c)
translates an inclusive RIFF endpoint to an exclusive API endpoint.
Seven actual fixture views confirm that stored 1000..2999 means native
[1000,3000), and changing the inclusive end to 3000 yields [1000,3001).
Forward, alternating, backward, count 3, stereo, and the absence of a
loop after FFmpeg stream copy are independently observed.

Two reference fixtures differing only in loop ID 7 versus 8 have exactly
the same native instrument loop view. The stored declaration receipt
correctly distinguishes them. Therefore equality in a convenient
reader's view does **not** establish equality of the entire WAV sampler
declaration.

```sh
# Requires the local libsndfile shared library (tested 1.2.2).
python -B wave_loop_sndfile_review.py received.wav
python -B -m unittest test_wave_loop_sndfile_review -v
# Separately compare the independently approved original.
python -B wave_loop_receipt.py approved.wav received.wav
```

The native command checks agreement between stored loop geometry/mode/count
and libsndfile's projected view, plus native sample geometry, with
a maximum of 16 loops (the API structure's cap). Exit 0 means agreement;
it can correctly report agreement for a file with no loop. It is not a
delivery approval on its own. A changed source, missing reader or unsupported
declaration returns unavailable. It does not reinterpret loop IDs or
tuning, prove actual player behavior, or modify audio.

## Audio-model padding masks: preserve the unpadded output geometry

[Transformers issue #52406](https://github.com/huggingface/transformers/issues/52406)
reports trailing valid mask positions introduced by the MoonshineStreaming
causal convolution's any-overlap rule. We independently checked the
pinned public source expression and used actual NumPy convolution of
unit dilation and all-one kernels against a separate tap-enumeration
oracle. This is the **mask arithmetic only**, not a model execution,
speech sample, ASR accuracy result or upstream patch.

With synthetic 400 valid input feature frames padded to 2,200 and two
kernel-5/stride-2 stages, valid prefix geometry is 200 then 100 frames.
Any-overlap gives 202 then 103. The eight-prefix native trial includes
zero, single, odd and equal-length controls; 12 stage masks disagree.
No model weights, GPU, audio file or paid API are needed.

For independent local observations:

```sh
python -S -B causal_mask_receipt.py approved.json observed.json --require-plan-sha256 HEX
```

Approved plan: `padded_frames`, a list of `stages` each containing
`kernel` and `stride`, and `samples` with unique opaque `id` and
`input_frames`. Observed: `samples` with the same IDs and
`stage_masks`, one explicit binary string per stage. This checks exact
valid prefix and invalid suffix positions, not just the number of one
bits. Same-count shifted masks fail. Bounded to contiguous right-padding,
unit dilation, causal left padding and positive strides, with independent
source hash; missing/extra samples fail. No hidden states or transcript
claims, no masking policy for arbitrary holes.

```sh
python -B replay_causal_mask_numpy.py /path/to/modeling_moonshine_streaming.py
```

Use NumPy 2.3.5 and the [public pinned source](https://github.com/huggingface/transformers/blob/f49b28caecaa/src/transformers/models/moonshine_streaming/modeling_moonshine_streaming.py)
with exact SHA-256
`73ce27a5da6cd727ca683dbff528651b7a2dc6e27133628f6da885f6c0cc1e4a`.
The replay checks the source expression but never imports or executes
the upstream model; it applies independent NumPy convolution to invented
feature-frame masks. Two stdlib tests cover 2,432 prefix/stride
configurations plus malformed, shifted and wrong-pin controls.

### Isolated actual PyTorch layer, CPU only

A separate [native layer replay](observed-causal-mask-torch.json)
uses PyTorch 2.14.0+cpu and extracts only the reviewed
`MoonshineStreamingCausalConv1d` class from the exact hash-pinned
public Python file. It does not import Transformers or download
model weights. Two tiny instances with fixed invented weights and
synthetic feature tensors execute on CPU.

The actual class yields 202 then 103 active positions from the
400-frame prefix; explicit prefix masking yields 200 then 100.
All seven nonempty synthetic prefixes have equal valid-prefix
convolution activations in both cases on this causal-only fixture.
The difference is in the trailing mask, not a demonstrated change
inside these valid convolution features. The downstream attention
and ASR/decoder claims in the upstream issue are deliberately **not**
tested here. Both native mask results agree with the independent
NumPy and integer-geometry checks.

```sh
python -m pip install numpy==2.3.5
python -m pip install --index-url https://download.pytorch.org/whl/cpu torch==2.14.0+cpu
python -B replay_causal_mask_torch.py /path/to/modeling_moonshine_streaming.py
```

Use a fresh environment and the source pin listed above. The exact
pinned class is executed, not arbitrary user-supplied Python code;
no full model, GPU or speech sample is involved. CI runs this separate
CPU calibration on Ubuntu, while the receipt itself remains
dependency-free.

### Padded encoder: check activations and mask independently

[Transformers #52405](https://github.com/huggingface/transformers/issues/52405)
reports two interacting errors in Moonshine's non-streaming encoder. The
[CPU replay](replay_padded_encoder.py) isolates the pinned source's three
convolution declarations, GroupNorm, tensor operations, length method and mask
block. It uses invented deterministic weights and synthetic waveforms, not
pretrained weights, speech, a full encoder, attention, or a decoder.

For a 32,000-sample input in a 176,000-sample batch, the full-window
convolution geometry gives 82 valid frames; the actual mask marks 84.
The separate activation check compares **all valid output values** against
the identical unpadded input (float64, absolute and relative tolerance 1e-9).

| Intervention | Valid activations equivalent | Mask exact |
|---|---:|---:|
| Neither | No | No |
| Mask only | No | Yes |
| Valid-prefix normalization only | Yes | No |
| Both | Yes | Yes |

Three unequal-length pairs (including 31,999 and 32,001 samples) give the
same verdicts; all four equal-length controls pass. The long row also
remains unchanged in every execution. Only seven of sixteen factorial
conditions pass both checks. This is a localized diagnostic, not a production
patch or evidence of transcription accuracy. The normalization intervention
uses per-row cropping, not a benchmarked batched implementation.

Run using Python with the official CPU PyTorch 2.14.0 wheel:

```sh
curl -fsSL https://raw.githubusercontent.com/huggingface/transformers/f49b28caecaa/src/transformers/models/moonshine/modeling_moonshine.py -o fixture-moonshine.py
python -B replay_padded_encoder.py fixture-moonshine.py
```

The exact source hash is checked before execution; the native CI compares all
16 categorical results to [the pinned observed report](observed-padded-encoder.json).

## Ordered, bounded voice synthesis under a stalled receiver

[OpenAI Agents Python #6705](https://github.com/openai/openai-agents-python/issues/6705)
reports growing audio queues when a receiver stalls. This separate study
runs the actual installed SDK 0.27.0 `StreamedAudioResult` class (pinned
source SHA-256), its internal text/audio scheduling and public stream
iterator, with artificial PCM sample identifiers and a fictional TTS
generator. Tracing is disabled; no API or model calls, speech samples,
audio composition, or network playback.

| Ordered segments | SDK active producers at barrier | SDK queued PCM bytes before consumption | Prototype active producers | Prototype generated PCM bytes after first chunk, receiver paused |
|---:|---:|---:|---:|---:|
| 8 | 8 | 131,072 | 3 | 20,480 |
| 32 | 32 | 524,288 | 3 | 20,480 |
| 128 | 128 | 2,097,152 | 3 | 20,480 |

**Version qualification:** the pinned 0.27.0 result predates the
[v0.28.0 opt-in admission limits](https://github.com/openai/openai-agents-python/releases/tag/v0.28.0)
([#6730](https://github.com/openai/openai-agents-python/pull/6730)).
The installed 0.28.0 VoicePipeline source explicitly provides
`max_concurrent_tts_calls` and `max_buffered_audio_bytes`; the latter
pauses new calls, and calls already running may finish above the
threshold. That is not a hard unread-byte bound. This experiment
therefore remains a versioned baseline, not an assertion that the
latest VoicePipeline lacks any limits or that Realtime is covered.

The two byte columns deliberately measure different things:
the SDK's actual queue at full producer completion without consumption
and the prototype's generated bytes after one delivered chunk including
chunks held by blocked producers. These are not process RSS measurements
or a speed benchmark. All completed streams reproduce every PCM byte in
order. On cancellation after the first delivered chunk, the prototype starts
only three of the remaining finite input segments and awaits cleanup.

[ordered_audio_window.py](ordered_audio_window.py) is a standalone
application-level admission prototype, **not an SDK or Linger patch**.
It consumes a finite ordered iterable of segment identifiers lazily;
the synthesis factory returns a cooperative async generator of bounded
byte chunks. Three active segments with two queued chunks each are
admitted, and each producer may also hold one pending chunk. The receiver
holds its own in-flight yielded chunk. There is no bound on provider-side
buffers, source iterable storage, allocator/RSS, transport latency, or
noncooperative third-party tasks. Failure propagates in segment order;
early receiver close explicitly closes sources and cancels/drains tasks.

```sh
python -m pip install 'openai-agents[voice]==0.27.0' 'numpy==2.5.5' 'openai==3.76.1'
python -B replay_voice_window.py
python -B -m unittest test_ordered_audio_window -v
```

[Recorded three sizes with completed and cancelled controls](observed-voice-window.json).

### Multi-agent interruption: reject old audio at the receiver

Cancelling synthesis is not a guarantee that an earlier audio envelope
will never arrive. [voice_floor.py](voice_floor.py) implements an explicit
single-speaker receiver floor: a new local grant advances generation even
when the owner name is unchanged. Receiver checks generation, owner,
strict next sequence, bounded aligned PCM16 bytes, and a terminal count.
Same PCM bytes in two different grants are legitimate; an old terminal
cannot close a newer generation.

The [actual loopback TCP replay](replay_voice_floor.py) uses two separate
speaker connections and the bounded synthesis prototype above. A chunk
produced before interruption is deliberately held and sent after a new
grant. It is not an assertion of a transport defect. A deliberately
unchecked receiver admits nine audio envelopes and four terminal
envelopes; the generation gate admits exactly four audio chunks and one
valid terminal, rejects the other eight events, and independently matches
the new turn's 192 PCM bytes. The old turn's one committed chunk remains
committed. There is no model, live microphone or device playback.

```sh
python -B replay_voice_floor.py
python -B -m unittest test_voice_floor -v
```

[Recorded 13 actual receiver outcomes](observed-voice-floor.json).
The grant comes from the local trusted controller, not a caller claiming
to be the current owner. Check and commit synchronously at the final
receiver boundary; another asynchronous buffer or hardware queue needs
its own invalidation. The receipt preserves an accepted-byte digest and
an optional independently declared expected chunk count. If the count
is unknown, a matching terminal only demonstrates consistency with what
arrived, not completeness of the intended speech. It is not authentication,
reordering recovery, overlap mixing, or a Linger/SDK patch.

### Browser interruption also needs to clear scheduled playback time

A receiver may reject every stale envelope while a previously accepted
audio buffer is already scheduled. The [native OfflineAudioContext
replay](replay_browser_voice.py) uses actual Chromium offline graph
rendering, 48 kHz, 1,280 frames; no microphone, speech synthesis,
model, audio device or audible playback. The first old node is active
and a second old node is scheduled in the future when the graph
suspends at frame 256. Separate old/new channels and their mixed
channel are checked against an independent per-frame arithmetic oracle.

| Stop all old nodes | Reset next-start cursor | Old support after interruption | New onset |
|---|---|---:|---:|
| No | No | 512 frames | 768 |
| No | Yes | 512 frames | 384 |
| Yes | No | 0 frames | 768 |
| Yes | Yes | 0 frames | 384 |

Only both controls match the entire intended timeline, including the
preserved played prefix. The stop-only case is still 384 frames (8 ms)
later than the declared fixture onset; that is not a real-time latency
benchmark. A consecutive interruption at frame 512 checks that a new
grant is not globally muted; all four channel sequences match, and C
starts at frame 640.

The [browser scheduler prototype](browser_voice_schedule.js) owns one
trusted local generation grant, tracks scheduled AudioBufferSourceNodes,
stops old active/future nodes at replacement, resets the local frame
cursor, and rejects a stale object grant. The application supplies the
audio context and routing. This does not recall audio already played
or clear buffers outside the tracked graph, does not authenticate a
remote speaker, and is neither a production Linger patch nor an SDK fix.

```sh
python -m pip install playwright==1.62.0
python -B replay_browser_voice.py --chrome /path/to/chromium
```

[Recorded actual rendered-frame verdicts](observed-browser-voice.json).

### Transport fragments need not end on PCM frame boundaries

An application may receive PCM16LE as arbitrary byte slices, rather than
the already aligned chunks expected by `VoiceFloor.audio`. A stereo frame
needs four bytes. Per-fragment truncation loses samples; carrying a partial
frame across interrupted speaker generations can splice two streams.

[PCMFragmentFloor](pcm_fragment_floor.py) is a separate receiver-side reference
adapter for ordered byte fragments. A trusted local grant fixes channels,
sample rate and generation; nonconsecutive or stale fragments are refused,
only complete interleaved frames are emitted, and at most one incomplete frame
is held. The terminal rejects a residual tail and, if independently supplied,
checks the expected total frame count. New grants discard older carry.
Returned PCM must still pass any downstream generation gate. No speaker
authentication, resampling, recovery from missing fragments or device playback
is claimed.

The native FFmpeg control writes 257 invented stereo marker frames at 48 kHz
to a WAV; Python's wave reader independently confirms exact samples.
Seven fragmentation strides (1, 3, 7, 31, 64, 127, 256 bytes) reconstruct the
same approved bytes; the deliberately naive per-fragment alignment/drop
control fails five of seven. There are also 117 exhaustive two-part cuts
across one, two and four channels, and stale carry/terminal controls.
These are data-path tests with invented sample values, not real speech,
network chunking measurements, or a Linger patch.

```sh
python -S -B -m unittest test_pcm_fragment_floor -v
```

### The native playback clock is not necessarily the source sample rate

A mono 240-sample fragment at 24 kHz represents 10 ms, not 5 ms on a
48 kHz output context. The existing same-rate scheduler is extended with
an explicit trusted source rate: `begin(owner, earliestFrame, sourceRate)`.
It gives Web Audio the actual rate and advances its output-frame cursor
by the source duration. The old two-argument call still means equal rates.
A chunk whose duration is not an integral output frame is refused before
scheduling; coalesce at a suitable boundary or use an independently tested
continuous resampler. It does not implement a fractional streaming
resampler or guarantee artifact-free separately resampled block edges.

The [actual native offline playback replay](replay_voice_rate.py) schedules
two original constant-valued marker buffers at each of 16, 24 and 48 kHz
into a 48 kHz Chromium OfflineAudioContext (no speech or hardware).
The intended lengths are 480 output frames each, with second onset 608.
A deliberately wrong same-rate interpretation gives only 160/240 frames
per block at 16/24 kHz and second onset 288/368 respectively. The explicit
rate version renders all six 480-frame buffers and correct onsets in
the three rate cases; equal-rate baseline matches. Threshold magnitude
0.125 on marker amplitude 0.25 is only a fixture activation oracle.
Fractional 44.1 kHz one-sample chunk is refused. The prior exact
interruption replay is unchanged. No Linger patch, real-time performance,
audio device, speech or actual model rate measurement is implied.

```sh
python -B replay_voice_rate.py --chrome /path/to/chromium
```

### End-to-end local voice data-path trial: odd fragments, source rate and interruption

The [combined executable example](replay_voice_pipeline.py) connects the
PCM fragment floor and rate-aware browser scheduler with a single synthetic
24 kHz source, actual native 48 kHz OfflineAudioContext renderer, and trusted
local old/new grants. It uses invented constant PCM marker values (no voice,
microphone, device, network provider or model). The Python framer receives
7-, 5- and 3-byte fragments; a partial old sample is held at interruption,
discarded on the new grant, and a late old byte is refused. Only complete
source frames cross the local Python-to-browser fixture boundary.

The browser initially schedules one old active and one future block.
At output frame 256 it stops both old nodes, rejects old work, and begins
the new block at frame 384. The independent rendered-channel oracle checks
256 played old frames before interruption, zero old support afterwards,
256 new frames (128 source samples), and mixed-channel agreement.

```sh
python -m pip install playwright==1.62.0
python -B replay_voice_pipeline.py --chrome /path/to/chromium
```

This is a local acceptance example for a multi-agent voice data path,
not a complete live TTS integration, transport benchmark, physical output
latency measurement or upstream Linger change. Scheduling may still need
a continuously resampled, bounded device queue with its own grant validation.

### Correct duration does not establish chunk-independent waveform

The [native browser boundary replay](replay_browser_wave_boundary.py) keeps
one speaker grant, equal source sample sequence and exact contiguous target
frame positions. In actual Chromium 143.0.7499.0, a six-point nonmusical
marker sequence `[0, .25, .25, -.25, -.25, 0]` at 24→48 kHz gives 12
output frames regardless of its partition, but the separate AudioBuffer
nodes disagree with a one-buffer native reference:

| Source partition | Differing output-frame index and values (reference → partition) |
|---|---|
| [6] | none |
| [3,3] | 5: 0 → .25 |
| [2,2,2] | 3: .25 → .375; 7: −.25 → −.5 |

Constant markers and equal-rate controls all match. This behavior is
consistent with the pinned Chromium [nonlooping buffer-end interpolation
implementation](https://github.com/chromium/chromium/blob/143.0.7499.0/third_party/blink/renderer/modules/webaudio/audio_buffer_source_handler.cc#L295-L335).
Web Audio does not require one particular resampling algorithm: this is
not a browser defect, speech quality or physical playback claim.

A diagnostic [linear 2x marker adapter](linear_2x_marker.py) holds one sample
within a trusted grant for lookahead, explicitly extrapolates the final
half-step, and drops the pending state at grant replacement. All 32
partitions of the six-point fixture produce the same target-rate array.
Scheduling the precomputed complete diagnostic arrays at 48 kHz also
matches the native one-buffer reference for both partitions. This is not
a bandlimited or production streaming resampler and does not claim
equivalent interpolation at other ratios. The tested old grant cannot
feed a new grant's interpolation state.

```sh
python -S -B -m unittest test_linear_2x_marker -v
python -B replay_browser_wave_boundary.py --chrome /path/to/chromium
```

The hosted fixture compares the recorded native behavior; a future engine
algorithm change may legitimately require a new calibration rather than
indicate an engine defect. The prior source-rate and interruption tests
remain separate. No model, music, voice, audio hardware or Linger change.

### Incremental target-rate chunks: waveform continuity and late arrival are separate

[Native incremental diagnostic replay](replay_incremental_voice_marker.py)
uses 384 invented dyadic 24 kHz marker samples and a native one-buffer
48 kHz reference (768 output frames). The grant-scoped diagnostic 2x
interpolator produces three 256-frame target-rate arrays with its
lookahead/tail policy. Feed each array into the real browser scheduling
adapter at successive OfflineAudioContext suspensions while the graph runs.
No actual network timing or live hardware is implied.

- On-time fixture arrivals at output frames 128 and 384 preserve every
  output sample of the contiguous native reference. Node starts are
  0, 256, 512.
- Deliberately late fixture arrival at frame 384 instead of 128 leaves
  a 128-frame silent gap before the next node. Starts 0, 384, 640.
  The independently shifted-reference oracle matches every output sample,
  while the contiguous reference correctly fails.

This demonstrates why exact source samples and a stateful interpolation
diagnostic do not by themselves eliminate buffer underruns. The 128 frames
are a deliberately arranged offline gap, not observed online latency or
a suggested buffer size. Source/target ratio remains the calibrated 2x
linear marker case, not production speech or a general resampler. The
prior completion and interruption tests are separate; no Linger patch.

```sh
python -B replay_incremental_voice_marker.py --chrome /path/to/chromium
```

### MP3 segment joins: packet order versus decoded timing

[MP3 join receipt](MP3-JOIN-RECEIPT.md) compares an approved ordered MP3
segment roster with the actual assembled delivery. A native synthetic
three-segment concat kept all 27 packet payloads in order but decoded
3,216 extra samples at 24 kHz; independently decoded segment frame
counts and PCM are checked separately from packet identity.

### Independently decoded WAV clock

[Native offline browser probe](replay_browser_decode_clock.py):
four complete PCM16 mono WAVs at 24 kHz versus a single WAV containing the
same source samples. Decode at 24, 44.1 and 48 kHz; record actual decoded
frame counts, cumulative discrepancy against a floor-based source clock,
and the independently measured whole-file count. The 2,400-frame cases
are exact-ratio controls; 2,401 frames at 44.1 kHz tests fractional
boundaries. The accompanying unit tests model integer truncation, not
observed browser behavior. The native action records actual measurements
without forcing the fractional case to a predicted result.
No codec padding, actual speech, physical playback or resampler quality
claim is involved. Equal frame counts do not establish equal PCM.

```sh
python -B -m unittest test_browser_decode_clock
python -B replay_browser_decode_clock.py --chrome /path/to/chromium
```

Actual [Chrome 159 hosted replay](https://github.com/aevumworks/onsetwitness/actions/runs/52503443703):
all five exact-ratio cases agreed. Four 2,401-frame source clips decoded at
44.1 kHz separately yielded 17,644 frames, while one decode yielded 17,647.
This is frame-count evidence, not an audible quality measurement.

#### An exact-rate PCM grouping primitive

`pcm_rate_grid.js` keeps fewer than `sourceRate/gcd(sourceRate, outputRate)`
source frames between pushes. For 24 kHz to 44.1 kHz this is at most 79
frames (3.29 ms of source PCM), independent of packet count. Every emitted
block has an integer output length; the final unaligned tail is returned
explicitly and must be handled by the caller. Never carry across unrelated
speakers, discontinuities or cancelled generations. It copies PCM without
changing it, does not implement a bandlimited or continuous filter, and
does not establish waveform equivalence.

```sh
node test_pcm_rate_grid.js
python -B replay_browser_rate_grid.py --chrome /path/to/chromium
```

The native comparison uses 80 diagnostic packets at 2,401 frames each.
It verifies source PCM conservation and compares actual decoded clock
lengths for ungrouped, grouped, and continuous WAVs. The first [80-packet native run](https://github.com/aevumworks/onsetwitness/actions/runs/52504069545)
rejected the assumption that exact-rate grouping necessarily equals the
whole-file decoded length. The error occurred after the source PCM
conservation check passed. Do not treat integer-rate alignment alone as
a decoder acceptance guarantee. The expanded native replay reports actual
whole/direct/grouped counts and checks several exact-ratio sizes against
the rational source clock; use `--require-aligned-clock` when both
whole-file equality and the source clock are required. A negative clock
verdict is deliberately retained in the report instead of hidden by a
hard-coded expected browser output.

The expanded [Chrome 159 calibration](https://github.com/aevumworks/onsetwitness/actions/runs/52504837413)
resolved the failed assumption precisely: 192,080 source frames at 24 kHz
correspond to **352,947** frames at 44.1 kHz. Eighty independent decodes
produced 352,880 frames; source-grid grouping produced 352,947; the
single whole-file decode produced **352,946**. Hence the rational source
clock, not a single decoder invocation, is the independent count oracle.
This is an actual count result on one browser version and fixture,
not a claim of identical waveforms or universal browser behavior.

`rational_frame_clock.py` checks each ordered decoded boundary against
the floor of the cumulative rational source clock. It rejects missing,
duplicate and reordered ordinal evidence; even a compensating late block
that restores the final total does not erase earlier discrepancies.
It reports counts only, and does not authenticate PCM content.

```sh
python -B -m unittest test_rational_frame_clock
python -B rational_frame_clock.py source-contract.json observed-counts.json
python -B replay_browser_rate_grid.py --chrome /path/to/chromium --require-source-clock
```

Source contract example: `{"source_rate":24000,"output_rate":44100,"source_frames":[2401,2401]}`.
Observation example: `[{"ordinal":0,"decoded_frames":4411},{"ordinal":1,"decoded_frames":4412}]`.
Exit 0 means every count boundary matches, 1 means count mismatch,
2 means malformed evidence. The stricter `--require-aligned-clock`
option additionally requires equality with the native whole-file decode;
it rejected the observed Chrome 159 case.

### Silence interval delivery

[Native silence interval review](SILENCE-INTERVAL-REVIEW.md): unchanged synthetic PCM, 12 native packetization trials; frame metadata preserves only 3 of 12 independently approved interval rosters.

## Broadcast Wave delivery can lose the first-sample origin

Nine actual FFmpeg stream copies at 48/96 kHz preserve decoded PCM exactly,
but three default copies omit BEXT and three explicit changes move the
origin by one sample. Three copies with BEXT enabled preserve the exact
64-bit origin, including a nonzero high word. See the [read-only BWF
receipt and replay](BWF-ORIGIN-RECEIPT.md). No music or recording is used;
fixtures are short synthetic PCM ramps.

### Locate selected-answer delay

[Voice stage receipt](VOICE-STAGE-RECEIPT.md) separates producer,
handoff, synthesis and rendering timestamps on an independently
established clock, excluding progress and other agents from the
selected answer. No dependencies; use alongside the audio marker
receipt, not as a substitute for actual audio capture.

- [Multichannel WAV role-to-samples receipt](WAVE-CHANNEL-ROSTER.md): exact per-speaker identity beyond sample bytes and unordered digests.
