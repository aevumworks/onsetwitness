# Wrap headerless integer PCM with an explicit sample contract

Raw audio bytes do not establish sampling rate, signedness, byte order,
channel count or framing. Preserve the producer's declared format instead
of guessing from a filename, length, or default output datatype.

[SoundFile #475](https://github.com/bastibe/python-soundfile/issues/475)
describes difficulty reading raw unsigned 8-bit mono files. In our tested
SoundFile versions (0.13.1 and 0.14.0) the reported read problem **did
not reproduce** with explicitly specified RAW PCM and int32 reads.
Both actual versions read 120 invented byte patterns correctly, including
odd-length mono files and segmented buffer reads.

This dependency-free wrapper admits explicit mono/stereo integer PCM:
unsigned/signed 8-bit, signed 16/24/32-bit, little or big endian.
Signed 8-bit samples are converted to WAVE's unsigned 8-bit codes;
big-endian values are byte-swapped, and interleaving is unchanged.
Odd data chunks get a RIFF pad byte that is not a sample. No resampling,
normalization, dithering or guessed padding of incomplete frames.

Approve a plan before conversion:

```json
{"rate":8000,"channels":1,"encoding":"PCM_U8","endian":"little","source_sha256":"APPROVED_RAW_DIGEST"}
```

```sh
python -S -B raw_pcm_wrap.py input.raw approved.json output.wav \
  --plan-sha256 APPROVED_PLAN_DIGEST
```

Exit 0 means output delivered and read back; 2 means unavailable or
refused. Source and plan are pinned, destination is exclusive, output
header and sample bytes are checked with Python's separate wave reader.
No overwrite. Files at most 16 MiB of raw bytes, rates up to 384 kHz,
one or two channels. No float, compressed codecs, arbitrary container
formats, inferred source format or fully general RF64/WAVE parser.
Failure during physical writing may leave a partial new file, not a
verified output.

## Actual independent native validation

Two SoundFile versions (both bundling libsndfile 1.2.2), 120 cases each, covering five
encodings, both byte orders, mono/stereo and six frame counts. Each
native full raw read, segmented raw buffer read and generated WAVE
decode matched an independent exact signed-32-bit sample oracle.
Ten real CLI files independently decoded correctly and existing paths
were refused. No user media or music was accessed.

[0.13.1 capture](raw-pcm-0131-observed.json) ·
[0.14.0 capture](raw-pcm-0140-observed.json).

```sh
python -S -B -m unittest test_raw_pcm_wrap
python -B raw_pcm_wrap_native.py
```
