# Selected-agent streaming audio acceptance control

A voice assistant can speak a progress update before completion but
deliver the actual answer only after the final event. In a multi-agent
runtime, another agent's audio or queued audio after cancellation
can also look like streaming. Distinguish those observations in a
controlled offline PCM test.

## Replay the diagnostic sample controls

```sh
python -S -B voice_stream_marker_trial.py
python -S -B -m unittest test_voice_stream_marker_receipt
```

Twelve actual local PCM16 WAV write/read and CLI controls use short
invented, distinct, nonmusical integer markers in a silent buffer.
Two valid cases pass (answer streaming and clean cancellation).
The other cases reveal progress followed by final-only answer,
progress alone, wrong agent, leaked or straddling post-cancel audio,
unknown nonzero samples, duplicate/reordered content, wrong sample
rate and wrong approval pin.

These are real file/decoder checks on synthetic diagnostic markers,
**not actual spoken responses, a physical speaker or microphone,
Linger/Seira behavior, a model API request, or a latency benchmark**.

## Instrument an offline test

The approval plan specifies a sample rate and total PCM frames,
selected owner, independently mapped final and/or cancel frame on
the same output timeline, and a roster of distinctive equal-length
nonzero PCM16 markers with unique IDs/owner/role (progress or answer).
The ordered required list contains selected-owner answer IDs.
A producer or test adapter must preserve exact diagnostic marker
samples in a recorded mono PCM16 WAV, leaving other frames silent.
For exact source examples see `voice_stream_marker_trial.py`.

```sh
python -S -B voice_stream_marker_receipt.py plan.json recorded.wav --require-plan-sha256 APPROVED_PLAN_SHA256
```

The earliest selected answer frame is reported separately from
progress. At least one complete selected answer marker must end at
or before the earlier terminal event, and required answer markers
must occur once and in the declared order. Late queued audio after
cancel (including a marker crossing the cutoff), wrong-owner audio,
unknown nonzero frames, missing or duplicate markers fail.
An ordinary final event is not a cancellation: later answer tail
playback is allowed if earlier substantive audio was observed.
The final/cancel positions must be independently instrumented on
the recorded sample clock; the checker does not infer event alignment.

Exit 0 = the controlled acceptance checks match, 1 = different,
2 = unavailable/ambiguous input. This is exact nonmusical marker
recognition, not speech recognition, real microphone output,
clock synchronization, audio resampling or proof of an app's
runtime streaming. A producer cannot manufacture its approval
from the observed file. Files are read only.

## Native Chromium offline renderer witness

The isolated research branch at
[94720f2](https://github.com/aevumworks/onsetwitness/commit/94720f2c459ad3632d56f2484c41e480a0d46028)
executed the six-case synthetic experiment successfully on the official
[GitHub Actions runner](https://github.com/aevumworks/onsetwitness/actions/runs/52959839078)
(job 163969716614). The actual OfflineAudioContext output was converted
exactly back to integer PCM16 and the file receiver checked it.
No player, microphone, Linger or Seira process was measured.

| Controlled renderer case | Observed selected answer | Terminal frame | Verdict |
| --- | --- | ---: | --- |
| Early substantive marker | frame 128 (after progress) | 512 | pass |
| Progress followed by final-only marker | frame 768 | 512 | fail |
| Progress only | none | 512 | fail |
| Revoked queued tail | frame 0, no old tail | 128 | pass |
| Naive cancellation (queued tail not revoked) | old tail at 128–256 | 128 | fail |
| Mixed wrong-owner negative control | B marker at 384–512 | 512 | fail |

All positions use the 48 kHz offline render sample clock. The
exact log-captured report is observed-rendered-voice-markers.json.
The stdlib test checks the pinned report without pretending to run
a new browser. The optional native command reproduces actual render
samples on an installed Chromium/Chrome environment:

```sh
python -S -B -m unittest test_rendered_voice_marker_evidence
python -B replay_rendered_voice_markers.py --chrome /path/to/chrome
```

The core distinction is between accepting an audio packet and
actually rendering it before the selected turn's terminal boundary.
This proves the intended diagnostic scheduling behavior under
controlled synthetic markers only, not production voice streaming.

## Receiver queue: revalidate after an asynchronous wait

The fragment gate can accept valid frame bytes before cancellation, yet
a downstream consumer may already hold a reservation while it awaits.
Simply clearing the queue does not recall a previously reserved packet.
`PCMDeliveryQueue` is a local single-event-loop reference that accounts
for pending **and reserved** frames, refuses excess capacity before
advancing sequence/carry, and rechecks the exact reservation identity
and generation immediately at commit. A new grant, including the same
owner on a new turn, invalidates the old reservation. A natural producer
finish allows queued frames to drain; cancel revokes pending and reserved
frames. Already committed audio cannot be recalled.

```sh
python -S -B -m unittest test_pcm_delivery_queue
python -S -B replay_pcm_delivery_queue.py
```

An actual asyncio consumer pauses after reserving a 32-frame answer tail.
The test commits the earlier answer, cancels, starts the same owner with a
new generation, then resumes the waiting consumer. The unchecked variant
uses the saved 64-byte payload; the guarded consumer returns zero old tail
bytes. Both resulting diagnostic buffers are written as actual PCM16 WAV
files and independently reviewed against the exact cancellation marker plan:
unchecked exits 1, guarded exits 0. The asynchronous events are controlled
fixtures; audio was not physically played, and no Linger session, speech
model, sound device or network was used. The tests also exercise 120 seeded
fragment schedules, stereo/multichannel frames, backpressure and natural
drain. This is not thread-safe, and a downstream asynchronous renderer must
repeat the generation check at its own commit boundary.
