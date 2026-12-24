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

from pronounce import (
    adapt_ipa_for_engine,
    elvish_to_canonical_ipa,
    elvish_to_kokoro_ipa,
    process_word,
)


@pytest.mark.parametrize(
    "word,expected",
    [
        ("Isildur", "iˈsilduɾ"),
        ("Namárië", "naˈmaːɾiɛ"),
        ("Caradhras", "kaˈɾaðɾas"),  # dh -> ð kept as one segment
        ("Eärendil", "ɛaˈɾɛndil"),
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
    assert phonemes == "...iˈsilduɾ,"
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
    assert phonemes == "naˈmaːɾiɛ"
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
        ("Barad-dûr", "ˈbaɾad ˈduːɾ"),
        ("Elbereth", "ɛlˈbɛɾɛθ"),
        ("Fladrif", "ˈfladɾiv"),
        ("Ioreth", "ˈjɔɾɛθ"),
        ("Lhongant", "ˈlhɔŋɡant"),
        ("Nindalf", "ˈnindalv"),
        ("Pharazôn", "faɾaˈzoːn"),
        ("Quenta", "ˈkwɛnta"),
        ("Quenya", "ˈkwɛnja"),
        ("Thranduil", "ˈθɾanduɪl"),
        ("Udûn", "uˈduːn"),
        ("Valaina", "vaˈlaɪna"),
        ("Valaquenta", "valaˈkwɛnta"),
    ],
)
def test_curated_overrides_fix_known_g2p_edge_cases(word, expected):
    """Verify known Appendix E & arda edge cases render accurately via Layer 2 rules or overrides.json."""
    assert elvish_to_kokoro_ipa(word) == expected


@pytest.mark.parametrize(
    "word,language,expected_canonical,expected_kokoro",
    [
        ("Namárië", "quenya", "naˈmaːriɛ", "naˈmaːɾiɛ"),
        ("Bragollach", "sindarin", "braˈɡɔllax", "bɾaˈɡɔllax"),
        ("Carcharoth", "sindarin", "ˈkarxarɔθ", "ˈkaɾxaɾɔθ"),
        ("Rochand", "sindarin", "ˈrɔxand", "ˈɾɔxand"),
        ("alph", "sindarin", "ˈalf", "ˈalf"),
        ("Ephel", "sindarin", "ˈɛfɛl", "ˈɛfɛl"),
        ("Fladrif", "sindarin", "ˈfladriv", "ˈfladɾiv"),
        ("Nindalf", "sindarin", "ˈnindalv", "ˈnindalv"),
        ("Ioreth", "sindarin", "ˈjɔrɛθ", "ˈjɔɾɛθ"),
        ("Iarwain", "sindarin", "ˈjarwaɪn", "ˈjaɾwaɪn"),
        ("Ioreth", "quenya", "ˈiɔrɛθ", "ˈiɔɾɛθ"),
        ("Lhongant", "sindarin", "ˈl̥ɔŋɡant", "ˈlhɔŋɡant"),
        ("Rhovanion", "sindarin", "r̥ɔˈvaniɔn", "ɾhɔˈvaniɔn"),
        ("Hwesta", "quenya", "ˈʍɛsta", "ˈhwɛsta"),
        ("Hyarmen", "quenya", "ˈçarmɛn", "ˈçaɾmɛn"),
        ("Hyarmentir", "quenya", "çarˈmɛntir", "çaɾˈmɛntiɾ"),
        ("Barad-dûr", "sindarin", "ˈbarad ˈduːr", "ˈbaɾad ˈduːɾ"),
        ("Belegaer", "sindarin", "ˈbɛlɛɡaɪr", "ˈbɛlɛɡaɪɾ"),
        ("Belegaer", "quenya", "bɛˈlɛɡaɛr", "bɛˈlɛɡaɛɾ"),
        ("Oiolossë", "quenya", "ɔɪɔˈlɔssɛ", "ɔɪɔˈlɔssɛ"),
        ("Oiolossë", "sindarin", "ɔiɔˈlɔssɛ", "ɔiɔˈlɔssɛ"),
        ("Araw", "sindarin", "ˈaraʊ", "ˈaɾaʊ"),
    ],
)
def test_canonical_vs_kokoro_appendix_e_rules(
    word, language, expected_canonical, expected_kokoro
):
    """Verify Layer 2 Appendix E rules and canonical-vs-Kokoro adapter split."""
    canonical = elvish_to_canonical_ipa(word, language=language)
    assert canonical == expected_canonical
    assert elvish_to_kokoro_ipa(word, language=language) == expected_kokoro
    assert adapt_ipa_for_engine(canonical, engine="kokoro") == expected_kokoro


def test_adapt_ipa_for_engine_modes_and_validation():
    """Verify canonical, kokoro, piper, and invalid engine handling."""
    sample = "ˈl̥ɔŋɡant r̥ɔˈvaniɔn ˈʍɛsta ˈçarmɛn"
    assert adapt_ipa_for_engine(sample, engine="canonical") == sample
    assert (
        adapt_ipa_for_engine(sample, engine="kokoro")
        == "ˈlhɔŋɡant ɾhɔˈvaniɔn ˈhwɛsta ˈçaɾmɛn"
    )
    assert (
        adapt_ipa_for_engine(sample, engine="piper")
        == "ˈlhɔŋɡant rhɔˈvaniɔn ˈhwɛsta ˈçarmɛn"
    )
    with pytest.raises(ValueError, match="Unsupported engine"):
        adapt_ipa_for_engine(sample, engine="unknown")


def test_process_word_compound_and_language_mode():
    """Verify hyphenated compound syllables and language-aware hiatus in process_word."""
    ipa, syll = process_word("Barad-dûr", language="sindarin")
    assert ipa == "ˈbaɾad ˈduːɾ"
    assert syll == "BA.rad-DÛR"

    q_ipa, q_syll = process_word("Belegaer", language="quenya")
    s_ipa, s_syll = process_word("Belegaer", language="sindarin")
    assert q_ipa == "bɛˈlɛɡaɛɾ" and q_syll == "be.LE.ga.er"
    assert s_ipa == "ˈbɛlɛɡaɪɾ" and s_syll == "BE.le.gaer"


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
    assert response.canonical_phonemes == "iˈsildur"
    assert "i.SIL.dur" in response.syllables  # Syllables are still processed!


def test_g2p_service_language_mode_and_validation(tmp_path, monkeypatch):
    """Verify G2PRequest accepts language='quenya'|'sindarin' and rejects invalid values."""
    from fastapi import HTTPException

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

    with patch("g2p_service.subprocess.run", side_effect=fake_run):
        q_resp = asyncio.run(
            g2p_service.convert_g2p(
                g2p_service.G2PRequest(text="Belegaer", language="quenya")
            )
        )
        s_resp = asyncio.run(
            g2p_service.convert_g2p(
                g2p_service.G2PRequest(text="Belegaer", language="sindarin")
            )
        )

    assert q_resp.phonemes == "bɛˈlɛɡaɛɾ"
    assert q_resp.canonical_phonemes == "bɛˈlɛɡaɛr"
    assert q_resp.syllables == "be.LE.ga.er"
    assert s_resp.phonemes == "ˈbɛlɛɡaɪɾ"
    assert s_resp.canonical_phonemes == "ˈbɛlɛɡaɪr"
    assert s_resp.syllables == "BE.le.gaer"

    with pytest.raises(HTTPException) as exc_info:
        asyncio.run(
            g2p_service.convert_g2p(
                g2p_service.G2PRequest(text="Belegaer", language="klingon")
            )
        )
    assert exc_info.value.status_code == 400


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
