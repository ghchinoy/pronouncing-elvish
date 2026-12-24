# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
and [Common Changelog](https://common-changelog.org/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- Add `[tool.ruff]`, `[tool.mypy]`, and `[project.optional-dependencies] dev` configuration in `pyproject.toml`.
- Add macOS Menu Bar commands (`Pronounce & Speak`, `Play / Pause Audio`) and VoiceOver labels in the `swift_app_poc/` client.
- Add `CHANGELOG.md` and Contributing guidance in `README.md`.

### Changed

- Align package, FastAPI service, and SME report versions to `1.2.0` via a single `pronounce.__version__` source of truth.
- Make `Dockerfile` self-contained by cloning the pinned `arda` commit in the builder stage, honoring `${PORT:-8080}`, and pinning non-root `appuser` to UID `1001`.
- Export deterministic runtime pins to `requirements.txt` from `uv.lock` and refresh dependencies (`fastapi 0.168.4`, `starlette 1.11.2`, `uvicorn 0.58.0`, `pydantic 2.14.4`).
- Expand GitHub Actions CI to Python `3.11`, `3.12`, and `3.13` with Node 24-native actions (`actions/checkout@v7`, `actions/setup-python@v7`), `ruff`, and `mypy`.
- Replace hardcoded local user paths in `g2p_service.py`, `pronounce.py`, `generate_report.py`, and `README.md` with portable defaults and relative links.

### Fixed

- Fix broken GitHub Actions CI by installing project dependencies (`pip install -e ".[dev]"`) and making `test_g2p_service_with_override_phonemes` and `test_report_generation` hermetic without requiring a host `kokoro-cli` binary.
- Fix macOS compile failure (`UIPasteboard` → `#if os(macOS)` `NSPasteboard`) and remove stray `Z景色` typealias in `swift_app_poc/ContentView.swift`.
- Fix Mypy return type annotation (`set[str] | None`) and deduplicate `FROZEN_KOKORO_TOKENS` in `tests/test_vocab_coverage.py`.

### Security

- Prevent rate-limit bypass via spoofed leftmost `X-Forwarded-For` headers in `g2p_service.py` (use rightmost proxy-appended IP only under `K_SERVICE` / `G2P_TRUST_PROXY=1`).
- Reject non-finite (`NaN`/`Inf`) `speed` values in `G2PRequest` and tighten CORS (`allow_credentials=False`, `allow_headers=["Content-Type"]`).
- Add `--` option terminators and subprocess timeouts to `kokoro-cli` invocations in `pronounce.py` and `generate_report.py`, and HTML-escape SME report fields.
- Exclude `.env*`, `.mypy_cache/`, `uv.lock`, and `AGENTS.md` in `.dockerignore` and `.gcloudignore`.

## [1.2.0] - 2026-11-24

_Initial standalone repository baseline prior to release tagging._

### Added

- Implement Quenya & Sindarin G2P CLI (`pronounce.py`), FastAPI microservice (`g2p_service.py`), SME HTML report generator (`generate_report.py`), custom `overrides.json` support, and Kokoro v1.0 token vocabulary regression tests.
- Add multi-stage Debian Trixie `Dockerfile` compiling pinned `kokoro-rs` (`v0.2.0`) and verifying the Kokoro v1.0 model archive SHA-256.
- Add standalone packaging (`pyproject.toml`, `LICENSE`, `NOTICE.md`) and Cloud Run production deployment documentation (`lhongant.mithlond.com` / `lhon.mithlond.com`).

### Security

- Harden `g2p_service.py` with strict Kokoro voice allowlist, input length bounds, leading-hyphen phoneme rejection, content-addressed WAV caching with TTL/count eviction, subprocess timeouts, path-traversal guards, sliding-window rate limiting, and restricted production CORS origins.

[Unreleased]: https://github.com/ghchinoy/pronouncing-elvish/compare/b9da790...HEAD
[1.2.0]: https://github.com/ghchinoy/pronouncing-elvish/commit/b9da790
