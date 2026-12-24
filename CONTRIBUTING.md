# Contributing to `pronouncing-elvish`

Contributions, bug reports, and linguistic feedback on Quenya & Sindarin
pronunciation rules are welcome!

## Development Setup

```bash
uv sync --extra dev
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

1. Cite the Tolkien linguistic source (e.g., *Appendix E*, *Parma Eldalamberon*,
   or Eldamo) and provide before/after IPA examples.
2. Ensure every emitted IPA character remains within Kokoro's token vocabulary
   (`tests/test_vocab_coverage.py`).
3. Add regression test cases in `tests/test_g2p_smoke.py`.

## Dependency Updates

`pyproject.toml` and `uv.lock` are the source of truth. Regenerate
`requirements.txt` from `uv.lock` rather than hand-editing it:

```bash
uv lock --upgrade
uv export --frozen --no-hashes --no-dev --no-emit-project --prune arda \
  --format requirements-txt -o requirements.txt
```
