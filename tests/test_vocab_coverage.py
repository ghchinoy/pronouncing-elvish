"""
tests/test_vocab_coverage.py

Regression tests to verify that all G2P mapped characters and output phonemes stay
strictly within Kokoro's actual token vocabulary. This prevents characters from
being silently dropped by kokoro-rs during speech synthesis.
"""

import os
import re
from pathlib import Path

import pytest

pytest.importorskip(
    "arda.pron", reason="arda library required for vocab coverage tests"
)

import generate_report
from pronounce import CHAR_MAP, DIPHTHONG_MAP, OVERRIDES, process_word

# Frozen copy of Kokoro's valid token vocabulary (parsed from tokens.txt v1.0).
# This ensures that the test works out-of-the-box in offline or CI environments.
FROZEN_KOKORO_TOKENS = {
    " ",
    "!",
    '"',
    "(",
    ")",
    ",",
    ".",
    ":",
    ";",
    "?",
    "A",
    "I",
    "O",
    "Q",
    "S",
    "T",
    "W",
    "Y",
    "a",
    "b",
    "c",
    "d",
    "e",
    "f",
    "h",
    "i",
    "j",
    "k",
    "l",
    "m",
    "n",
    "o",
    "p",
    "q",
    "r",
    "s",
    "t",
    "u",
    "v",
    "w",
    "x",
    "y",
    "z",
    "æ",
    "ç",
    "ð",
    "ø",
    "ŋ",
    "œ",
    "ɐ",
    "ɑ",
    "ɒ",
    "ɔ",
    "ɕ",
    "ɖ",
    "ə",
    "ɚ",
    "ɛ",
    "ɜ",
    "ɟ",
    "ɡ",
    "ɣ",
    "ɤ",
    "ɥ",
    "ɨ",
    "ɪ",
    "ɯ",
    "ɰ",
    "ɲ",
    "ɳ",
    "ɴ",
    "ɸ",
    "ɹ",
    "ɻ",
    "ɽ",
    "ɾ",
    "ʁ",
    "ʂ",
    "ʃ",
    "ʈ",
    "ʊ",
    "ʋ",
    "ʌ",
    "ʎ",
    "ʒ",
    "ʔ",
    "ʝ",
    "ʣ",
    "ʤ",
    "ʥ",
    "ʦ",
    "ʧ",
    "ʨ",
    "ʰ",
    "ʲ",
    "ˈ",
    "ˌ",
    "ː",
    "̃",
    "β",
    "θ",
    "χ",
    "ᵊ",
    "ᵝ",
    "ᵻ",
    "—",
    "“",
    "”",
    "…",
    "→",
    "↓",
    "↗",
    "↘",
    "ꭧ",
}


def load_local_tokens() -> set[str] | None:
    """Attempts to locate and parse Kokoro's tokens.txt from the default location.

    Returns None if the local tokens file is not found.
    """
    path = os.path.expanduser("~/.local/share/kokoro/models/v1.0/tokens.txt")
    if not os.path.exists(path):
        return None

    tokens = set()
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.rstrip("\n")
            if not line:
                continue
            # Handle space token line ("  16")
            if line.startswith("  "):
                tokens.add(" ")
                continue
            parts = line.rsplit(" ", 1)
            if len(parts) == 2:
                tokens.add(parts[0])
    return tokens


def get_valid_tokens() -> set[str]:
    """Returns the token vocabulary to check against, preferring local tokens.txt."""
    local_tokens = load_local_tokens()
    if local_tokens is not None:
        return local_tokens
    return FROZEN_KOKORO_TOKENS


def test_char_map_coverage():
    """All characters in CHAR_MAP's mapped values must be valid Kokoro tokens."""
    valid_tokens = get_valid_tokens()
    for elvish_char, ipa_val in CHAR_MAP.items():
        for char in ipa_val:
            assert char in valid_tokens, (
                f"Emitted character {char!r} from CHAR_MAP['{elvish_char}'] = {ipa_val!r} "
                f"is not a valid Kokoro token!"
            )


def test_diphthong_map_coverage():
    """All characters in DIPHTHONG_MAP's mapped values must be valid Kokoro tokens."""
    valid_tokens = get_valid_tokens()
    for dip, ipa_val in DIPHTHONG_MAP.items():
        for char in ipa_val:
            assert char in valid_tokens, (
                f"Emitted character {char!r} from DIPHTHONG_MAP['{dip}'] = {ipa_val!r} "
                f"is not a valid Kokoro token!"
            )


def test_literal_outputs_coverage():
    """All literal IPA and special markers emitted by G2P must be valid Kokoro tokens."""
    valid_tokens = get_valid_tokens()

    # Stress mark
    assert "ˈ" in valid_tokens, "Stress mark ˈ is not a valid Kokoro token!"

    # Space character (word separation)
    assert " " in valid_tokens, "Space is not a valid Kokoro token!"

    # Other raw IPA characters we might append (including Layer 2 Appendix E rules)
    literals = ["j", "k", "w", "f", "v", "ç", "x", "ɾ", "h", "l"]
    for char in literals:
        assert char in valid_tokens, (
            f"Literal output character {char!r} is not a valid Kokoro token!"
        )


def test_appendix_e_diagnostic_words_vocab_coverage():
    """Verify every Layer 2 Appendix E rule produces strictly valid Kokoro tokens."""
    valid_tokens = get_valid_tokens()
    words = [
        ("Bragollach", "sindarin"),
        ("Carcharoth", "sindarin"),
        ("Rochand", "sindarin"),
        ("alph", "sindarin"),
        ("Ephel", "sindarin"),
        ("Fladrif", "sindarin"),
        ("Nindalf", "sindarin"),
        ("Ioreth", "sindarin"),
        ("Iarwain", "sindarin"),
        ("Lhongant", "sindarin"),
        ("Rhovanion", "sindarin"),
        ("Hwesta", "quenya"),
        ("Hyarmen", "quenya"),
        ("Barad-dûr", "sindarin"),
        ("Belegaer", "quenya"),
        ("Belegaer", "sindarin"),
        ("Oiolossë", "quenya"),
        ("Araw", "sindarin"),
    ]
    for word, lang in words:
        phonemes, _ = process_word(word, language=lang, engine="kokoro")
        assert phonemes, f"Expected non-empty phonemes for {word!r}"
        for char in phonemes:
            assert char in valid_tokens, (
                f"Emitted character {char!r} (U+{ord(char):04X}) in {word!r} "
                f"({lang}) -> {phonemes!r} is not a valid Kokoro token!"
            )


def test_workbook_phrases_vocab_coverage():
    """Verify that all 5 Elvish workbook phrases stay strictly within Kokoro's token vocabulary."""
    phrases = [
        "Elen síla lúmenn’ omentielvo",
        "Namárië",
        "Lasto beth lammen",
        "Aurë entuluva",
        "A Elbereth Gilthoniel",
    ]

    valid_tokens = get_valid_tokens()

    for phrase in phrases:
        for word in phrase.split():
            phonemes, _ = process_word(word)
            for char in phonemes:
                assert char in valid_tokens, (
                    f"Emitted character {char!r} in word {word!r} "
                    f"from phrase {phrase!r} is not a valid Kokoro token!"
                )


def test_overrides_vocab_coverage():
    """Every curated overrides.json entry must be normalized and stay within Kokoro's token vocab."""
    valid_tokens = get_valid_tokens()
    assert len(OVERRIDES) > 0, "Expected curated entries in overrides.json"
    for key, ipa_val in OVERRIDES.items():
        assert key == key.strip().lower(), f"Override key not normalized: {key!r}"
        assert ipa_val, f"Override value for {key!r} must be non-empty"
        for char in ipa_val:
            assert char in valid_tokens, (
                f"Override character {char!r} (U+{ord(char):04X}) in "
                f"OVERRIDES[{key!r}] = {ipa_val!r} is not a valid Kokoro token!"
            )


def test_workbook_expected_ipa_codepoint_alignment():
    """Enforce exact codepoint parity between docs/elvish_workbook.md, generate_report.py, and live G2P."""
    workbook_path = (
        Path(__file__).resolve().parent.parent / "docs" / "elvish_workbook.md"
    )
    text = workbook_path.read_text(encoding="utf-8")

    elvish_phrases = re.findall(r"\*\*Elvish\*\*:\s*`([^`]+)`", text)
    expected_ipas = re.findall(r"\*\*Expected IPA\*\*:\s*`([^`]+)`", text)
    assert len(elvish_phrases) == 5, (
        f"Expected 5 workbook phrases, found {len(elvish_phrases)}"
    )
    assert len(expected_ipas) == len(elvish_phrases)

    valid_tokens = get_valid_tokens()

    for (phrase, doc_ipa), report_item in zip(
        zip(elvish_phrases, expected_ipas, strict=True),
        generate_report.WORKBOOK_EXAMPLES,
        strict=True,
    ):
        computed = " ".join(ipa for w in phrase.split() if (ipa := process_word(w)[0]))
        assert doc_ipa == computed, (
            f"Workbook Expected IPA mismatch for {phrase!r}: "
            f"doc={doc_ipa!r} != computed={computed!r}"
        )
        assert report_item["phrase"] == phrase
        assert report_item["expected_ipa"] == computed, (
            f"generate_report.py Expected IPA mismatch for {phrase!r}: "
            f"report={report_item['expected_ipa']!r} != computed={computed!r}"
        )
        for char in doc_ipa:
            assert char in valid_tokens, (
                f"Workbook Expected IPA character {char!r} (U+{ord(char):04X}) "
                f"in {phrase!r} is not a valid Kokoro token!"
            )
