# Contributing to `pronouncing-elvish`

Contributions, bug reports, and linguistic feedback on Quenya & Sindarin
pronunciation rules are welcome!

## Development Setup

```bash
uv sync --extra service --extra dev
```

## Quality Checks

All core checks are hermetic and run without requiring a compiled `kokoro-cli`
binary or ONNX weights:

```bash
.venv/bin/ruff check .
.venv/bin/ruff format --check .
.venv/bin/mypy g2p_service.py pronounce.py generate_report.py tools/ tests/
.venv/bin/pytest tests/ -v
```

If you have `kokoro-cli` and the local Kokoro v1.0 model installed,
`tests/test_kokoro_integration.py` will run automatically alongside the
hermetic tests.

## Linguistic Rule Changes

For changes to Quenya or Sindarin G2P rules (`CHAR_MAP`, `DIPHTHONG_MAP`,
stress placement, or `overrides.json`):

1. Review [`docs/overrides.md`](./docs/overrides.md) first to decide whether the
   change belongs in `overrides.json` (lexical exception / loanword) or as a
   systematic rule in `pronounce.py` / `arda`.
2. Cite the Tolkien linguistic source (e.g., *Appendix E*, *Parma Eldalamberon*,
   or Eldamo) and provide before/after IPA examples using exact IPA codepoints.
3. Ensure every emitted IPA character remains within Kokoro's token vocabulary
   (`tests/test_vocab_coverage.py`).
4. Add regression test cases in `tests/test_g2p_smoke.py`,
   `tests/corpus_proper_nouns.json`, or `tests/corpus_sentences.json`.

## Dependency Updates

`pyproject.toml` and `uv.lock` are the source of truth. Regenerate
`requirements.txt` from `uv.lock` rather than hand-editing it:

```bash
uv lock --upgrade
uv export --frozen --no-hashes --no-dev --extra service --no-emit-project --prune arda \
  --format requirements-txt -o requirements.txt
```
