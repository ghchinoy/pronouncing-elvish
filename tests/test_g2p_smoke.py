"""
tests/test_g2p_smoke.py

Lightweight smoke tests for the Elvish grapheme-to-phoneme (G2P) layer. These do
NOT require the Kokoro TTS binary — they only exercise `elvish_to_kokoro_ipa`,
which is pure Python on top of `arda`'s syllabifier.

The tests skip cleanly if `arda` is unavailable (so they can't be collected in an
environment that lacks it, which would otherwise trip `pronounce.py`'s import-time
guard). In CI, `arda` is installed via the project's dependencies.
"""

import asyncio
from unittest.mock import MagicMock, patch

import pytest

# Skip the whole module (before importing `pronounce`, which hard-exits if arda is
# missing) when arda cannot be imported.
pytest.importorskip("arda.pron", reason="arda library required for G2P smoke tests")

from pronounce import elvish_to_kokoro_ipa, process_word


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


def test_repeated_syllable_y_classification():
    """Test that repeated syllables with 'y' (consonant vs vowel) are correctly classified."""
    # In 'yalyaly', the first 'y' is a consonant /j/ (followed by 'a') and the second is a vowel /y/ (end of word)
    assert elvish_to_kokoro_ipa("yalyaly") == "jaˈljaly"


def test_process_word_unifies_punctuation():
    """Verify that process_word preserves speech-affecting punctuation correctly."""
    # Test word with leading and trailing punctuation
    phonemes, syllables = process_word("...Isildur,")
    assert phonemes == "...iˈsilduɹ,"
    assert syllables == "...i.SIL.dur,"

    # Test word with no letters (only non-speech-affecting punctuation)
    phonemes, syllables = process_word("(((")
    assert phonemes == ""
    assert syllables == "((("

    # Test word with no letters (only speech-affecting punctuation)
    phonemes, syllables = process_word("!!!")
    assert phonemes == "!!!"
    assert syllables == "!!!"

    # Test speech-affecting vs non-speech-affecting punctuation
    # '(' and ')' are non-speech-affecting, so they should be filtered in phonemes but kept in syllables
    phonemes, syllables = process_word("(Namárië)")
    assert phonemes == "naˈmaːɹiɛ"
    assert syllables == "(na.MÁ.ri.ë)"


def test_phoneme_overrides_via_json(monkeypatch):
    """Test that overrides loaded from overrides.json take precedence."""
    import pronounce

    monkeypatch.setitem(pronounce.OVERRIDES, "testoverride", "custom-test-ipa")
    assert elvish_to_kokoro_ipa("testoverride") == "custom-test-ipa"
    assert elvish_to_kokoro_ipa("TESTOVERRIDE") == "custom-test-ipa"


@pytest.mark.parametrize(
    "word,expected",
    [
        ("Barad-dûr", "ˈbaɹad ˈduːɹ"),
        ("Elbereth", "ɛlˈbɛɹɛθ"),
        ("Fladrif", "ˈfladɹiv"),
        ("Ioreth", "ˈjɔɹɛθ"),
        ("Lhongant", "ˈlhɔŋɡant"),
        ("Nindalf", "ˈnindalv"),
        ("Pharazôn", "faɹaˈzoːn"),
        ("Quenta", "ˈkwɛnta"),
        ("Quenya", "ˈkwɛnja"),
        ("Thranduil", "ˈθɹanduɪl"),
        ("Udûn", "uˈduːn"),
        ("Valaina", "vaˈlaɪna"),
        ("Valaquenta", "valaˈkwɛnta"),
    ],
)
def test_curated_overrides_fix_known_g2p_edge_cases(word, expected):
    """Verify known Appendix E & arda edge cases render accurately via arda fixes or overrides.json."""
    assert elvish_to_kokoro_ipa(word) == expected


@pytest.mark.parametrize(
    "word,language,expected",
    [
        ("Gondolîn", None, "GON.do.lîn"),
        ("Mîriel", None, "MÎ.ri.el"),
        ("Bragollach", None, "bra.GOL.laχ"),
        ("Thranduil", None, "ΘRAN.duil"),
        ("Lhongant", None, "LHOŊ.gant"),
        ("Rhovanion", None, "rho.VA.ni.on"),
        ("Quenta", None, "QUEN.ta"),
        ("Valaquenta", None, "va.la.QUEN.ta"),
        ("Alqualondë", None, "al.qua.LON.dë"),
        ("Valaina", None, "va.LAI.na"),
        ("Galadriel", None, "ga.LAD.ri.el"),
        ("Belegaer", "sindarin", "BE.le.gaer"),
        ("Belegaer", "quenya", "be.LE.ga.er"),
        ("Oiolossë", "quenya", "oi.o.LOS.së"),
        ("Oiolossë", "sindarin", "o.i.o.LOS.së"),
    ],
)
def test_arda_fork_syllabification_fixes(word, language, expected):
    """Verify pinned ghchinoy/arda elvish-fixes syllabification and stress rules."""
    from arda.pron import display_word, syllabify

    assert display_word(syllabify(word, language=language)) == expected


def test_g2p_service_with_override_phonemes(tmp_path, monkeypatch):
    """Test that the HTTP API supports override_phonemes in G2PRequest."""
    import g2p_service

    monkeypatch.setattr(g2p_service, "AUDIO_CACHE_DIR", str(tmp_path))
    fake_cli = tmp_path / "kokoro-cli"
    fake_cli.write_text("#!/bin/sh\n", encoding="utf-8")
    monkeypatch.setenv("KOKORO_CLI_PATH", str(fake_cli))

    def fake_run(cmd, **_kwargs):
        out_idx = cmd.index("--out") + 1
        with open(cmd[out_idx], "wb") as f:
            f.write(b"RIFF\x00\x00\x00\x00WAVEfmt ")
        return MagicMock(returncode=0)

    request = g2p_service.G2PRequest(
        text="Isildur", override_phonemes="custom-forced-phonemes"
    )
    with patch("g2p_service.subprocess.run", side_effect=fake_run):
        response = asyncio.run(g2p_service.convert_g2p(request))

    assert response.phonemes == "custom-forced-phonemes"
    assert "i.SIL.dur" in response.syllables  # Syllables are still processed!


def test_report_generation(tmp_path, monkeypatch):
    """Verify that generate_report.py generates a report.html hermetically."""
    import generate_report

    fake_cli = tmp_path / "kokoro-cli"
    fake_cli.write_text("#!/bin/sh\n", encoding="utf-8")
    monkeypatch.setenv("KOKORO_CLI_PATH", str(fake_cli))

    def fake_run(cmd, **_kwargs):
        out_idx = cmd.index("--out") + 1
        with open(cmd[out_idx], "wb") as f:
            f.write(b"RIFF\x00\x00\x00\x00WAVEfmt ")
        return MagicMock(returncode=0, stderr="")

    output_dir = tmp_path / "audio_outputs"
    with patch("generate_report.subprocess.run", side_effect=fake_run):
        generate_report.main(output_dir=str(output_dir))

    report_file = output_dir / "report.html"
    assert report_file.exists(), "report.html should be created!"
    content = report_file.read_text(encoding="utf-8")
    assert "Elen síla lúmenn" in content
    assert "Namárië" in content
    assert "Lasto beth" in content
