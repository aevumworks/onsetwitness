# Match the approved audio track before waveform analysis

Media files can have several audio tracks with equal durations. An automatic decoder choice is not evidence of the intended track. This is particularly relevant when a video-analysis pipeline extracts audio before applying onset, pitch or speech checks. FFmpeg supports explicitly mapping an input audio-stream ordinal; the choice must be approved independently.

For a trusted ordinary local MOV/MP4, capture the fingerprint of the explicitly selected audio stream (zero-based **audio** ordinal, not container stream index):

```sh
python -B audio_track_receipt.py capture approved.mov --audio-ordinal 1 > plan.json
python -S -B audio_track_receipt.py verify approved.mov plan.json delivered.wav --plan-sha256 APPROVED_PLAN_SHA256
```

Capture needs installed FFmpeg and decodes to mono signed PCM16 little-endian at 48 kHz. Verify only needs Python: pin the approved capture and source bytes, check actual independently delivered WAV's rate, whole frame count and exact PCM digest. Exit 0 all agree, 1 disagreement, 2 unavailable. No original, plan or delivered WAV is modified. Explicit bounds: 16 MiB input, ten seconds decoded audio, ordinary MOV/MP4 only. The native capture uses a private temporary local copy and refuses selections exceeding the sample limit; do not use it as a general decoder or sandbox for arbitrary media. The digest describes this fixed decode/downmix, not perceptual quality, source-native PCM or a universal track identifier across remuxes. If two tracks decode to identical PCM, this check cannot establish which physical track was selected. Record the decoder version if recreating the capture.

## Native observation

FFmpeg 7.1.6, 18 actual selection/approval combinations: nine tiny synthetic MOV video containers, mono/mono, mono/stereo and stereo/mono audio layouts, with either default track or no default requested at mux time (the container may assign one). Each contains two distinct deterministic **nonmusical** sample streams; no recordings or musical material. For both possible independently approved track ordinals, compare automatic decoding and explicit-map reference decoding. All automatic outputs have the right frame count but nine fail the approved PCM identity; all 18 explicit controls match. This is a demonstration of ambiguous approval versus automatic selection, not an FFmpeg defect or estimate for ordinary user videos.

```sh
python -B audio_track_native.py
python -S -B -m unittest test_audio_track_receipt
```

[Captured cases](observed-audio-track.json). Actual automatic selection may vary across FFmpeg versions; the invariant is explicit-reference equality and refusal of an incorrect PCM waveform.
