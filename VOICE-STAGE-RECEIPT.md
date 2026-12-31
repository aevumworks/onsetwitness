# Locate the first selected-answer delay

The PCM marker receipt establishes which controlled audio reached a
renderer and when. It does not explain *where* earlier text waited.
This complementary offline trace receipt identifies the first recorded
stage at or after finalization for one independently selected answer ID.

Four timestamps are required: producer output available, handoff received,
synthesizer output ready, and rendered. Each is an integer nanosecond
timestamp in the **same independently established clock domain**. The
trace includes a finalization timestamp in that clock. It is not a
clock synchronization tool. Rendered means actual instrumented render
event, not queue insertion. An adjacent stage duration is unavailable
if either endpoint is absent. Other agent answers or progress do not
count as the selected answer.

Example (synthetic timestamps; save these two objects as separate files):

Plan:
```json
{"owner":"A","answer_id":"first-clause","clock_id":"fixture"}
```

Trace:
```json
{"clock_id":"fixture","final_ns":40,"events":[
  {"owner":"A","id":"p1","kind":"progress","stage":"rendered","ns":5},
  {"owner":"A","id":"first-clause","kind":"answer","stage":"produced","ns":10},
  {"owner":"A","id":"first-clause","kind":"answer","stage":"handed_off","ns":20},
  {"owner":"A","id":"first-clause","kind":"answer","stage":"synth_ready","ns":45},
  {"owner":"A","id":"first-clause","kind":"answer","stage":"rendered","ns":50}
]}
```

```sh
python -S -B voice_stage_receipt.py plan.json trace.json --require-plan-sha256 APPROVED_PLAN_SHA256
python -S -B -m unittest test_voice_stage_receipt
```

The example returns 1 and locates the first stage at or after final at
`synth_ready`, despite progress at 5. This is a timing observation,
not a diagnosis of why a stage waited. Exit 0 = selected answer rendered
strictly before final; 1 = complete trace but final or later; 2 = missing,
contradictory or unavailable evidence. Equal timestamps are not evidence
of strictly earlier output. A plan pin must come from independent review,
not the observed trace.

## Why distinguish text and audio?

In an offline source-method experiment on Linger
[15c0f6c](https://github.com/simplexai-labs/linger/tree/15c0f6c078246d839bd737df97bf9660f7b52630),
the actual incremental text chunker accumulated short prefixes before
emitting clauses, even when more text was expected. With four observed
configuration profiles, five ordinary invented text pairs (English,
Chinese, mixed language, short and long), and four transport delta
sizes, 56 of 80 runs emitted a clause before the second text arrived;
24 buffered. All 80 preserved text after whitespace normalization.

A separate actual TaskTracker source-method experiment (eight invented
two-task sequences) returned an update at the first reported snapshot,
not at an earlier working snapshot. Repeated snapshots did not
re-announce the report. Both experiments executed the public TypeScript
methods locally, offline; they did not execute a Linger voice session,
a provider, or measure real audio. The timing numbers in the example
above are illustrative, **not measured Linger stage delays**.
