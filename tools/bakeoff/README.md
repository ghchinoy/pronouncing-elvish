# TTS Engine & Voice Bake-Off Harness (`tools/bakeoff/`)

Reusable blind listening and latency benchmark toolkit for evaluating new TTS
engines and voices against the `arda.pron` + `pronounce.py` Elvish IPA pipeline
as open-weight speech models evolve.

> Excluded from production Docker/Cloud Run builds via `.dockerignore` and
> `.gcloudignore`.

## Contents

| Script | Purpose |
| :--- | :--- |
| [`generate_bakeoff.py`](./generate_bakeoff.py) | Synthesizes all phrases × contenders, applies `-16 LUFS` loudness normalization (`ffmpeg loudnorm`), anonymizes filenames (`wb1_s01.mp3`…`s2_s07.mp3`), benchmarks cold/warm latency and footprints, and builds the static blind-review page in `audio_outputs/bakeoff/`. |
| [`tally_scores.py`](./tally_scores.py) | Aggregates downloaded or Firestore-exported `schema_version: 1` JSON ballots into a ranked Markdown leaderboard and per-phrase table for ADR documentation. |

## Generating a Blind Bake-Off Bundle

```bash
# Default: 64 kbps mono MP3, -16 LUFS normalized, anonymized filenames (~850 KB total)
.venv/bin/python3 tools/bakeoff/generate_bakeoff.py

# Skip warm benchmarks (faster when only refreshing audio/UI)
.venv/bin/python3 tools/bakeoff/generate_bakeoff.py --skip-benchmarks

# Lossless WAV output (still -16 LUFS normalized unless --no-loudnorm is passed)
.venv/bin/python3 tools/bakeoff/generate_bakeoff.py --format wav
```

### Environment Overrides

| Variable | Default |
| :--- | :--- |
| `KOKORO_CLI_PATH` | `~/projects/kokoro-rs/target/release/kokoro-cli` |
| `KOKORO_MODEL_DIR` | `~/.local/share/kokoro/models/v1.0` |
| `MOONSHINE_CLI_PATH` | `~/projects/moonshine-go/bin/moonshine` |
| `MOONSHINE_LIB_DIR` | `~/projects/moonshine-go/.moonshine/lib` |
| `MOONSHINE_TTS_CACHE` | `~/Library/Caches/moonshine_voice/download.moonshine.ai/tts` |
| `MOONSHINE_TTS_DATA` | `~/projects/github/moonshine/core/moonshine-tts/data` |

## Adding Future TTS Engines or Voices

1. Add a new contender entry to `CONTENDERS` in [`generate_bakeoff.py`](./generate_bakeoff.py).
2. Add its CLI invocation branch in `run_cold_synthesis()` (must accept raw IPA
   phonemes so every contender synthesizes the identical `arda.pron` + `pronounce.py`
   phoneme string).
3. Keep `LOUDNORM_FILTER` (`-16 LUFS`) enabled so loudness disparities do not
   confound blind SME preference ratings.

## Publishing to `mithlond-web`

In the sibling `../mithlond-web` repository:

```bash
make sync-elvish-bakeoff   # copies index.html, benchmarks.json, and anonymized *.mp3 (preserves submit-hook.js)
make frontend-start        # preview at http://localhost:5002/elvish-bakeoff/
make deploy-frontend       # publish to https://www.mithlond.com/elvish-bakeoff/
```

## Tallying Colleague Ballots

```bash
# Pull directly from Cloud Firestore (uses gcloud auth; zero extra Python deps)
export BAKEOFF_FIRESTORE_PROJECT=<your-gcp-project>
export BAKEOFF_FIRESTORE_DATABASE=<your-firestore-db>   # default: (default)
.venv/bin/python3 tools/bakeoff/tally_scores.py --firestore --blind-only

# Pull from Firestore and snapshot raw <uid>.json ballots locally for archival
.venv/bin/python3 tools/bakeoff/tally_scores.py --firestore --save-ballots ./ballots --blind-only

# Combine Firestore ballots with manually downloaded JSON files
.venv/bin/python3 tools/bakeoff/tally_scores.py --firestore ./ballots/*.json

# Tally local JSON files only
.venv/bin/python3 tools/bakeoff/tally_scores.py ./ballots/ --blind-only
```
