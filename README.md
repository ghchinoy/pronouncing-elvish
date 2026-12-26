# Pronouncing Elvish: G2P & Speech Synthesis Suite

[![CI](https://github.com/ghchinoy/pronouncing-elvish/actions/workflows/ci.yml/badge.svg)](https://github.com/ghchinoy/pronouncing-elvish/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](./LICENSE)

Offline grapheme-to-phoneme (G2P) converter and neural speech synthesizer for J.R.R. Tolkien's **Quenya** and **Sindarin** Elvish languages.

Combines the **Arda Linguistic Parser** (`digitaltolkien/arda`) for syllabification and stress placement with **`kokoro-rs`** (`kokoro-cli`) to translate Elvish orthography into Kokoro-compatible IPA phonemes and studio-grade `.wav` audio.

## Table of Contents

- [Quick Start](#quick-start)
- [Usage](#usage)
- [Architectural Pipeline](#architectural-pipeline)
- [Local Development Setup](#local-development-setup)
- [Configuration](#configuration)
- [Docker & Production Deployment](#docker--production-deployment)
- [Repository Overview](#repository-overview)
- [Testing](#testing)
- [Contributing](#contributing)
- [License & Attribution](#license--attribution)

---

## Quick Start

Install Python dependencies (Python 3.11+ required):

```bash
git clone https://github.com/ghchinoy/pronouncing-elvish.git
cd pronouncing-elvish

# Core G2P / IPA library & CLI only (depends only on `arda`, zero web-server deps)
uv sync

# Including the FastAPI HTTP service (`g2p_service.py`) and dev tools
uv sync --extra service --extra dev

# Or using standard pip
python3 -m venv .venv
source .venv/bin/activate
pip install -e .                 # core G2P/IPA only
pip install -e ".[service,dev]"  # with FastAPI service + dev tools
```

Run a dry-run linguistic analysis immediately (no TTS binary required):

```bash
python3 pronounce.py "Elen síla lúmenn’ omentielvo" --phonemes-only
```

---

## Usage

### 1. Command-Line Interface (`pronounce.py`)

```bash
./pronounce.py "<elvish_text>" [voice_id_or_name] [--language <quenya|sindarin>] [--speed <0.5..2.0>] [--canonical] [--play] [--phonemes-only] [--override-ipa <ipa>]
```

- **`--language <quenya|sindarin>`**: Disambiguates Quenya hiatus & consonantal `y` from Sindarin diphthongs, final `-f → v`, and initial `i+V → j`.
- **`--speed <0.5..2.0>`**: Controls synthesis rate (try `0.85` for poetic/ceremonial verse; default `1.0`).
- **`--canonical`**: Also prints pure Tolkien Appendix E canonical IPA alongside Kokoro-adapted IPA.
- **`--phonemes-only` / `--dry-run`**: Prints syllables and Kokoro IPA phonemes without invoking `kokoro-cli`.
- **`--play`**: (macOS) Plays back the generated `.wav` file via `afplay`.
- **`--override-ipa <ipa>`**: Forces a custom IPA string for TTS synthesis (see [`docs/overrides.md`](./docs/overrides.md) for persistent `OVERRIDES_PATH` and `overrides.json` guidance).
- **Voices**: Supports built-in Kokoro v1.0 voices—**`ef_dora`** (Spanish) and **`if_sara`** (Italian) are recommended for the purest Elvish monophthongs and tapped `/ɾ/`, with **`bf_emma`** / **`bm_george`** as top English-trained options (see [`docs/voice_selection.md`](./docs/voice_selection.md) for the full acoustic comparison).

```bash
# Analyze and synthesize Eärendil with recommended Spanish voice ef_dora
./pronounce.py "Eärendil" ef_dora --language quenya --play

# Speak Frodo's greeting at ceremonial poetic pacing
./pronounce.py "Elen síla lúmenn’ omentielvo." ef_dora --language quenya --speed 0.85 --play
```

### 2. FastAPI Web Service (`g2p_service.py`)

Install the optional `service` extra (`uv sync --extra service` or `pip install -e ".[service]"`), then run:

```bash
uvicorn g2p_service:app --reload --host 127.0.0.1 --port 8080
```

- **`GET /health`**: Returns service health status.
- **`POST /api/g2p`**: Converts Elvish orthography to IPA phonemes, returns syllable breakdowns, and caches the synthesized WAV file.

  Request:
  ```json
  {
    "text": "Namárië",
    "voice": "ef_dora",
    "language": "quenya",
    "speed": 0.85
  }
  ```

  Response:
  ```json
  {
    "status": "success",
    "clean_text": "Namárië",
    "syllables": "na.MÁ.ri.ë",
    "phonemes": "naˈmaːɾiɛ",
    "canonical_phonemes": "naˈmaːriɛ",
    "audio_url": "/api/audio/3c1427a97940c906718b321.wav"
  }
  ```

- **`GET /api/audio/{filename}`**: Serves a cached content-addressed `.wav` audio stream.

### 3. SME Review & Blind TTS Bake-Off (`tools/bakeoff/`)

```bash
# Single-engine SME alignment report for the 5 workbook phrases
python3 generate_report.py

# Blind, loudness-normalized (-16 LUFS) multi-engine/voice TTS bake-off bundle
python3 tools/bakeoff/generate_bakeoff.py

# Tally exported colleague JSON ballots into a ranked Markdown leaderboard
python3 tools/bakeoff/tally_scores.py ./ballots/ --blind-only
```

See [`tools/bakeoff/README.md`](./tools/bakeoff/README.md) for adding future TTS engines/voices, environment overrides, and syncing the static bundle to `mithlond-web`.

---

## Architectural Pipeline

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="./docs/diagrams/pronunciation_pipeline-dark.webp">
  <img alt="Pronouncing Elvish — Three-Layer G2P and Synthesis Pipeline" src="./docs/diagrams/pronunciation_pipeline-light.webp">
</picture>

1. **Linguistic Parsing ([`arda`](https://github.com/digitaltolkien/arda)):** Tokenization, syllable segmentation, and penultimate/antepenultimate stress computation.
2. **Phonetic Conversion ([`pronounce.py`](./pronounce.py)):** Converts Elvish orthography into canonical Tolkien Appendix E IPA (`elvish_to_canonical_ipa`, supporting optional `--language quenya|sindarin`, digraphs `dh`/`th`/`ch`/`ng`/`qu`/`ph`/`lh`/`rh`/`hw`/`hy`, Sindarin final `-f → v`, initial `i+V → j`, and hyphenated compounds), then adapts it via `adapt_ipa_for_engine` into Kokoro IPA tokens (including alveolar tap `ɾ` and velar `x`) with optional overrides from [`overrides.json`](./overrides.json).
3. **Neural Synthesis (`kokoro-cli`):** Streams validated IPA phonemes into the local Rust-compiled Kokoro v1.0 engine to produce `.wav` audio.

---

## Local Development Setup

### Prerequisites

- **Python 3.11+** (CI tests 3.11, 3.12, and 3.13; production container runs Debian Trixie / Python 3.13)
- **Rust & Cargo** (only required for audio synthesis with `kokoro-cli`)
- **FFmpeg** (required for audio playback/processing)

### Building the Kokoro Synthesis Engine

For local audio synthesis, compile the pinned `kokoro-rs` CLI binary:

```bash
git clone https://github.com/ghchinoy/kokoro-rs.git
cd kokoro-rs
git checkout aadcf4a30b4f8b88bdb30d204a6af32e662b6b71
cargo build --release --bin kokoro-cli
```

Point `KOKORO_CLI_PATH` at the compiled binary (defaults to `~/projects/kokoro-rs/target/release/kokoro-cli`).

### Updating Dependencies

[`pyproject.toml`](./pyproject.toml) and [`uv.lock`](./uv.lock) are the source of truth. [`requirements.txt`](./requirements.txt) is generated from `uv.lock` for the Docker runtime stage—never hand-edit it:

```bash
uv lock --upgrade
uv export --frozen --no-hashes --no-dev --extra service --no-emit-project --prune arda --format requirements-txt -o requirements.txt
```

---

## Configuration

| Variable | Purpose | Default |
| :--- | :--- | :--- |
| `ARDA_PATH` | Optional fallback local checkout of `arda` if not pip-installed | *(unset)* |
| `KOKORO_CLI_PATH` | Path to compiled `kokoro-cli` binary | `~/projects/kokoro-rs/target/release/kokoro-cli` |
| `KOKORO_WARM_WORKER` | Persistent `kokoro-cli serve` worker mode (`auto`, `1`, or `0`) | `auto` |
| `PRONOUNCING_ELVISH_PATH` | Module root used by `g2p_service.py` | Directory containing `g2p_service.py` |
| `AUDIO_CACHE_DIR` | Directory for cached synthesized `.wav` files | `<PRONOUNCING_ELVISH_PATH>/temp_audio` |
| `OVERRIDES_PATH` | Custom word-to-IPA JSON override map | `./overrides.json` |
| `G2P_RATE_LIMIT_REQUESTS` | Max `POST /api/g2p` requests per window per IP | `30` |
| `G2P_RATE_LIMIT_WINDOW_SECONDS` | Sliding rate-limit window in seconds | `60` |
| `G2P_TRUST_PROXY` | Set to `1` to read rightmost `X-Forwarded-For` outside Cloud Run | Auto-enabled when `K_SERVICE` is set |

---

## Docker & Production Deployment

### Build & Run Locally with Docker

The multi-stage [`Dockerfile`](./Dockerfile) is fully self-contained: it compiles the pinned `kokoro-rs` binary, clones the pinned `arda` commit, verifies the Kokoro v1.0 model archive SHA-256, installs locked Python dependencies from `requirements.txt`, and runs `uvicorn` as non-root `appuser` honoring `${PORT:-8080}`.

```bash
docker build -t pronouncing-elvish .
docker run -p 8080:8080 pronouncing-elvish
```

### Production Cloud Run Service

The service is deployed to Google Cloud Run as `elvish-g2p-tts-api` behind two custom domains:

| Domain | Purpose |
| :--- | :--- |
| `https://lhongant.mithlond.com` | Primary production endpoint |
| `https://lhon.mithlond.com` | Alias pointing to the same Cloud Run service |

*lhôn* is Sindarin for "sound/voice" (long *ô*, ASCII-ized for CNAMEs); *lhongant* = "voice-shape". CORS is restricted to `www.mithlond.com`, `lhongant.mithlond.com`, `lhon.mithlond.com`, `candir.mithlond.com`, and `localhost`/`127.0.0.1` for local development.

---

## Repository Overview

| File / Folder | Purpose |
| :--- | :--- |
| [`pronounce.py`](./pronounce.py) | Main CLI tool and G2P conversion engine (`elvish_to_kokoro_ipa`, `process_word`). |
| [`g2p_service.py`](./g2p_service.py) | FastAPI HTTP microservice with voice allowlist, rate limiting, and content-addressed WAV caching. |
| [`generate_report.py`](./generate_report.py) | Generates an HTML SME auditory review sheet for workbook phrases. |
| [`overrides.json`](./overrides.json) | Custom word-level IPA overrides applied prior to rule-based G2P (see [`docs/overrides.md`](./docs/overrides.md)). |
| [`docs/overrides.md`](./docs/overrides.md) | Override decision tree, user customization (`OVERRIDES_PATH`, `--override-ipa`), contributor checklist, and provenance table. |
| [`docs/elvish_workbook.md`](./docs/elvish_workbook.md) | Curated Quenya & Sindarin practice phrases with linguistic breakdowns. |
| [`docs/pronunciation_guidance.md`](./docs/pronunciation_guidance.md) | Quenya & Sindarin phonetic rules, diphthongs, and stress algorithm reference. |
| [`docs/voice_selection.md`](./docs/voice_selection.md) | Evidence-backed Kokoro voice recommendations, acoustic rationale, and pacing tips. |
| [`docs/using_arda.md`](./docs/using_arda.md) | Practical API reference for the underlying `arda` package. |
| [`Dockerfile`](./Dockerfile) | Self-contained multi-stage Rust + Debian Trixie Python container build. |
| [`CHANGELOG.md`](./CHANGELOG.md) | Release and change history (Keep a Changelog). |
| [`tests/`](./tests) | Hermetic G2P, Kokoro token vocabulary, and API security test suite. |
| [`tools/bakeoff/`](./tools/bakeoff) | Reusable blind SME TTS bake-off generator (`generate_bakeoff.py`) and ballot tallying CLI (`tally_scores.py`). |
| [`examples/swift_app_poc/`](./examples/swift_app_poc) | Proof-of-concept SwiftUI client for macOS/iOS. |

---

## Testing

All core tests are hermetic and run **without** requiring a compiled `kokoro-cli` binary (end-to-end synthesis tests in [`tests/test_kokoro_integration.py`](./tests/test_kokoro_integration.py) auto-skip when `kokoro-cli` or the local Kokoro v1.0 model is absent):

```bash
ruff check .
ruff format --check .
mypy g2p_service.py pronounce.py generate_report.py tools/ tests/
pytest tests/ -v
```

GitHub Actions ([`.github/workflows/ci.yml`](./.github/workflows/ci.yml)) runs lint, format, typecheck, and pytest across Python 3.11, 3.12, and 3.13.

---

## Contributing

Pull requests and issues are welcome. For larger changes—especially modifications to Quenya or Sindarin G2P phonetic rules—please open an issue first with linguistic citations and expected IPA output.

Before submitting a PR:
1. Run `ruff check .`, `ruff format --check .`, `mypy g2p_service.py pronounce.py generate_report.py tools/ tests/`, and `pytest tests/ -v`.
2. Ensure any new IPA symbols remain within Kokoro's token vocabulary (verified by `tests/test_vocab_coverage.py`).

---

## License & Attribution

MIT-licensed (see [`LICENSE`](./LICENSE)). Third-party attributions for **`arda`** (James Tauber / Digital Tolkien Project, MIT) and **Kokoro** are documented in [`NOTICE.md`](./NOTICE.md) and must be retained.
