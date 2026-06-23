# -*- coding: utf-8 -*-
"""
tests/test_g2p_smoke.py

Lightweight smoke tests for the Elvish grapheme-to-phoneme (G2P) layer. These do
NOT require the Kokoro TTS binary — they only exercise `elvish_to_kokoro_ipa`,
which is pure Python on top of `arda`'s syllabifier.

The tests skip cleanly if `arda` is unavailable (so they can't be collected in an
environment that lacks it, which would otherwise trip `pronounce.py`'s import-time
guard). In CI, `arda` is installed via the project's dependencies.
"""

import pytest

# Skip the whole module (before importing `pronounce`, which hard-exits if arda is
# missing) when arda cannot be imported.
pytest.importorskip("arda.pron", reason="arda library required for G2P smoke tests")

from pronounce import elvish_to_kokoro_ipa  # noqa: E402


@pytest.mark.parametrize(
    "word,expected",
    [
        ("Isildur", "iˈsilduɹ"),
        ("Namárië", "naˈmaːɹiɛ"),
        ("Caradhras", "kaˈɹaðɹas"),  # dh -> ð kept as one segment
        ("Eärendil", "ɛaˈɹɛndil"),
    ],
)
def test_known_ipa_renderings(word, expected):
    assert elvish_to_kokoro_ipa(word) == expected


def test_stress_mark_present():
    """Every multi-syllable rendering must carry exactly one primary-stress mark."""
    ipa = elvish_to_kokoro_ipa("Elentári")
    assert ipa.count("ˈ") == 1


def test_long_vowel_uses_length_mark():
    """Acute-accented long vowels must render with the IPA length mark."""
    assert "aː" in elvish_to_kokoro_ipa("Namárië")


def test_c_is_k_and_qu_is_kw():
    calma = elvish_to_kokoro_ipa("calma")
    assert "k" in calma and "c" not in calma  # 'c' always realized as /k/
    assert "kw" in elvish_to_kokoro_ipa("Quenya")
