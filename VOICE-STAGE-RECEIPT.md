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

## Review multiple independently selected answers

For a turn where several agents or answer clauses are in the same
instrumented clock domain and share one finalization, use an approved
roster of exact owner/answer-ID pairs instead of repeatedly scanning the
recorder export:

```json
{"clock_id":"fixture","answers":[
  {"owner":"A","answer_id":"first-clause"},
  {"owner":"B","answer_id":"first-clause"}
]}
```

The trace has the same `clock_id`, single `final_ns` and event schema
as before. An answer ID may repeat across different owners, but the
same pair cannot repeat in the plan. Up to 4,096 selections are
supported. The receipt retains one complete original-format report per
pair in plan order and a count of each verdict:

```sh
python -S -B voice_stage_receipt.py plan.json trace.json --batch --require-plan-sha256 APPROVED_PLAN_SHA256
```

The batch verdict is unavailable if any required answer lacks evidence;
otherwise final-or-later if any selected answer is final-or-later;
otherwise early-answer. The existing exit codes and individual timing
reports are unchanged. Other answer events and progress never credit the
selected answer. A progress event reusing a selected answer pair is
invalid, even if another independent answer would pass. The trace is
validated once in original recorder order rather than sorted to make
a contradictory history appear valid.

This is not a clock-alignment tool and does not infer finalization for
different turns. Pass separate traces for independently finalized turns
or conversations; it does not prove that the recorder actually observed
audio. The batch implementation keeps only selected stage data and each
selected owner's earliest progress/count while walking the same event
list, with no repeated full-trace scan.

Run the synthetic repeat against the previously trusted single-answer
implementation at `b574986ad8c9175df768184ab2056d5d4c8aa1f0`:

```sh
python -S -B benchmark_voice_stage_batch.py /path/to/baseline/voice_stage_receipt.py
```

The benchmark compares every individual receipt's complete serialized
bytes against the old single-answer implementation, including mixed
owners and missing stages. No live Linger session, external service or
audio file is involved.

A local CPython 3.12.16 test used 50,497 invented recorder events and
128 selected answer pairs. Median of three alternating runs:
128 prior single-answer scans took 15.123 seconds, shared scan
0.1413 seconds (about 107×). Complete individual reports agreed,
SHA-256 `3d2a0f86691d8ed717502a2799bb041d7a0383ea8758e1a72f49f5aa2cd5e419`.
Forty smaller randomized rosters also matched the prior single-answer
implementation. This measures offline receipt computation, not voice
response latency or model throughput.
