# Do not claim early voice playback across unrelated clocks

The [same-clock stage receipt](VOICE-STAGE-RECEIPT.md) is deliberately
unchanged. A coordinator's server-final timestamp and a selected
answer's receiver-side render marker are not directly comparable if
their clocks differ. An early progress message, wrong agent, queue
event or caption is not evidence of substantive rendered audio.

For an actual receiver trace, independently approve the response ID,
selected owner/answer ID, named receiver and final clocks, and a
justified bound on how much worker-minus-receiver offset can change
between calibration events and the final event. The timestamp
intervals must use the same nanosecond unit and account for clock
resolution and instrumentation uncertainty. If no justified bound
exists, do not combine those clocks.

For one calibration exchange with client send A, worker receive B,
worker send C, client receive D, the worker-minus-client offset is
conservatively bounded by `[C_low-D_high, B_high-A_low]`, widened
by the approved offset-change bound. Intersect all exchanges; no
assumption of equal one-way delays. An inconsistent intersection is
unavailable. If server final is [F_low,F_high], its receiver-clock
interval becomes [F_low-offset_high,F_high-offset_low].

The receiver verdict is strictly early only if the latest possible
selected marker is earlier than the earliest possible final. It is
at-or-after only if the earliest possible marker is at or after the
latest possible final. Otherwise the result is inconclusive. Equality
at the earliest final does not prove early.

## Example

Plan:
```json
{"response_id":"turn","owner":"A","answer_id":"x","receiver_clock":"receiver","final_clock":"worker","max_offset_change_ns":0}
```

Trace (invented integer ns values, not an actual network measurement):
```json
{"final":{"response_id":"turn","clock":"worker","kind":"server-final","ns":[500,500]},
 "calibrations":[{"a":[100,100],"b":[143,143],"c":[145,145],"d":[115,115]},
 {"a":[200,200],"b":[244,244],"c":[246,246],"d":[212,212]}],
 "markers":[{"response_id":"turn","owner":"A","answer_id":"x","kind":"answer","clock":"receiver","ns":[459,465]}]}
```

```sh
python -S -B bounded_voice_clock.py plan.json trace.json --plan-sha256 APPROVED_DIGEST
```

Exit 0 strictly early, 1 at-or-after, 2 inconclusive or unavailable
(distinguished in the JSON). The example is inconclusive because
the worker final maps to receiver [457,466]. For a client-observed
final event use the same receiver clock, `client-observed-final`,
empty calibration list and zero drift bound. Do not conflate
client-observed final with server final.

Only markers explicitly declared as selected answers in this response
are considered. The earliest recorded marker is not necessarily the
first physical audio heard. The tool does not identify audio, compare
wall-clock logs, establish synchronization, or infer missing evidence.
For real multi-host work the caller must establish the calibration
protocol, clock IDs, bounds, correlation and actual render instrumentation.

## Actual scoped calibration controls

32 real local socketpair roundtrips, four injected offsets (including
zero and negative), eight trips each. Both endpoints used one underlying
monotonic clock with a known artificial offset; all conservative
intervals contained that injected value. Twelve synthetic marker/final
controls built around these measured intervals correctly distinguished
early, at-or-after and inconclusive despite earlier progress/wrong-agent
markers. 1,000 seeded feasible interval scenarios independently check
that a conclusive verdict never contradicts the constructed truth.
No audio was generated or played, no real room or device was measured.
[Recorded control outcomes](bounded-voice-clock-observed.json).

```sh
python -S -B -m unittest test_bounded_voice_clock
python -S -B bounded_voice_clock_native.py
```
