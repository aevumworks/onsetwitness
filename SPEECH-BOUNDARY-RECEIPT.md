# Check useful speech release before synthesis

[OpenAI Agents SDK #7177](https://github.com/openai/openai-agents-python/issues/7177)
reports missing Urdu, Arabic and Armenian sentence boundaries.
The report contains a proposed change. This independent receipt
does not submit a competing patch.

Seven invented, explicitly segmented text fixtures (including
Urdu abbreviations, Arabic questions, Armenian, English, Hindi
and Chinese controls) were fed to the actual splitter with four
character chunk sizes and two minimum sentence lengths.
Each runtime was tested in 56 deterministic text streams:

| Runtime | Streams with missed early release | Final nonspace text preserved |
| --- | ---: | ---: |
| Installed Agents SDK 0.30.0 | 40 | 56/56 |
| Pinned upstream source 1f447a8 | 32 | 56/56 |

The pinned main source adds Hindi boundaries (all eight Hindi
streams now pass). Urdu, Urdu with abbreviations, Arabic and
Armenian still hold the entire response in all 32 streams.
English and Chinese controls pass on both. This measures
source characters and chunk positions, **not audio playback,
model generation speed, observed milliseconds, or real TTS**.
No model, provider or network request was made in the replay.

```sh
python -S -B speech_boundary_receipt.py speech-boundary-example.json
python -S -B -m unittest test_speech_boundary_receipt
```

The example contains native released text and explicitly approved
sentence-end offsets, measured in Unicode code points in the
original string. The checker evaluates every received chunk:
release only complete approved sentences once later non-whitespace
text is present and the minimum normalized length is reached.
It compares the cumulative released non-whitespace code points to
the approved source prefix and reports early, late or wrong
release steps. Whitespace fidelity, language detection and
sentence segmentation themselves are not certified. The fixture
replay separately verifies that final held plus released nonspace
text equals the original. It is not a replacement sentence parser.

[Installed release capture](speech-boundary-observed.json) ·
[Pinned main source capture](speech-boundary-main-observed.json).
The source-only replay requires the exact upstream file with SHA-256
`2c8d2713b17c4e49d6c4949c5f8d5a4714a2088ce1ae413fcf1ecfce6e148abd`;
the installed replay uses `openai-agents==0.30.0`.
