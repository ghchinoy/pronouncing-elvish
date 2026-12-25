"""
tests/test_proper_noun_corpus.py

Canonical proper-noun regression corpus (80+ Quenya, Sindarin, and attested
Middle-earth names cross-checked against LotR Appendix E and Eldamo) plus
automated governance hygiene checks for `overrides.json`.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip(
    "arda.pron", reason="arda library required for proper-noun corpus tests"
)

from pronounce import elvish_to_canonical_ipa, elvish_to_kokoro_ipa
from tests.test_vocab_coverage import get_valid_tokens

REPO_ROOT = Path(__file__).resolve().parent.parent
CORPUS_PATH = Path(__file__).resolve().parent / "corpus_proper_nouns.json"
OVERRIDES_PATH = REPO_ROOT / "overrides.json"

PROPER_NOUNS: list[dict[str, Any]] = json.loads(CORPUS_PATH.read_text(encoding="utf-8"))


def test_proper_noun_corpus_meets_size_and_uniqueness_floor() -> None:
    """Ensure the canonical proper-noun regression corpus stays >= 50 unique entries."""
    assert len(PROPER_NOUNS) >= 50, (
        f"Expected at least 50 canonical proper nouns, found {len(PROPER_NOUNS)}"
    )
    seen: set[tuple[str, str | None]] = set()
    for entry in PROPER_NOUNS:
        key = (entry["name"].lower(), entry.get("language"))
        assert key not in seen, f"Duplicate proper-noun corpus entry: {key!r}"
        seen.add(key)


@pytest.mark.parametrize("entry", PROPER_NOUNS, ids=[e["name"] for e in PROPER_NOUNS])
def test_proper_noun_corpus_canonical_and_kokoro_ipa(entry: dict[str, Any]) -> None:
    """Verify every canonical proper noun matches its verified Appendix E & Kokoro IPA."""
    lang = entry.get("language")
    assert (
        elvish_to_canonical_ipa(entry["name"], language=lang)
        == entry["expected_canonical_ipa"]
    )
    assert (
        elvish_to_kokoro_ipa(entry["name"], language=lang)
        == entry["expected_kokoro_ipa"]
    )


@pytest.mark.parametrize("entry", PROPER_NOUNS, ids=[e["name"] for e in PROPER_NOUNS])
def test_proper_noun_corpus_kokoro_vocab_coverage(entry: dict[str, Any]) -> None:
    """Every Kokoro IPA character in the proper-noun corpus must exist in tokens.txt."""
    valid_tokens = get_valid_tokens()
    ipa = elvish_to_kokoro_ipa(entry["name"], language=entry.get("language"))
    assert ipa
    for ch in ipa:
        assert ch in valid_tokens, (
            f"Character {ch!r} (U+{ord(ch):04X}) in {entry['name']!r} -> {ipa!r} "
            f"is not a valid Kokoro token!"
        )


def test_overrides_json_hygiene() -> None:
    """Enforce docs/overrides.md governance: sorted lowercase keys, valid IPA codepoints."""
    raw = json.loads(OVERRIDES_PATH.read_text(encoding="utf-8"))
    assert isinstance(raw, dict) and len(raw) > 0

    keys = list(raw.keys())
    assert keys == sorted(keys), (
        f"overrides.json keys must be alphabetically sorted: {keys!r}"
    )

    valid_tokens = get_valid_tokens()
    corpus_names = {e["name"].lower() for e in PROPER_NOUNS}

    for key, ipa in raw.items():
        assert key == key.strip().lower(), (
            f"Override key must be lowercase/trimmed: {key!r}"
        )
        assert isinstance(ipa, str) and ipa.strip(), f"Empty IPA for override {key!r}"
        # Guard against common Unicode lookalike mistakes documented in docs/overrides.md
        assert "g" not in ipa, (
            f"Override {key!r} uses ASCII 'g' (U+0067); use IPA 'ɡ' (U+0261): {ipa!r}"
        )
        assert "ɹ" not in ipa, (
            f"Override {key!r} uses English approximant 'ɹ'; use alveolar tap 'ɾ': {ipa!r}"
        )
        assert "'" not in ipa, (
            f"Override {key!r} uses ASCII apostrophe; use IPA primary stress 'ˈ' (U+02C8): {ipa!r}"
        )
        assert ":" not in ipa, (
            f"Override {key!r} uses ASCII colon; use IPA length mark 'ː' (U+02D0): {ipa!r}"
        )
        for ch in ipa:
            assert ch in valid_tokens, (
                f"Override {key!r} contains invalid Kokoro token {ch!r} (U+{ord(ch):04X})"
            )
        assert key in corpus_names, (
            f"Shipped override {key!r} must also be covered in tests/corpus_proper_nouns.json"
        )
