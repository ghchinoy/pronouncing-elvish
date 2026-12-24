"""
tests/test_sentence_corpus.py

Regression tests over attested short-to-medium Quenya and Sindarin phrases and
multi-clause sentences (LotR, The Silmarillion, Unfinished Tales).

- Hermetic tests always run in CI and validate syllable segmentation, canonical
  Appendix E IPA, Kokoro-adapted IPA, punctuation preservation, onset-stress
  alignment, and strict Kokoro token-vocabulary compliance.
- Live synthesis tests run automatically when `kokoro-cli` and local Kokoro v1.0
  weights are present, checking multi-clause WAV integrity, clipping, active
  speech ratio, and duration-per-syllable pacing.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip(
    "arda.pron", reason="arda library required for sentence corpus tests"
)

from pronounce import process_word
from tests.test_kokoro_integration import (
    KOKORO_CLI_PATH,
    _assert_valid_wav,
    _kokoro_runtime_available,
)
from tests.test_vocab_coverage import get_valid_tokens

CORPUS_PATH = Path(__file__).resolve().parent / "corpus_sentences.json"
CORPUS: list[dict[str, Any]] = json.loads(CORPUS_PATH.read_text(encoding="utf-8"))

# Representative subset spanning short/medium Quenya & Sindarin multi-clause sentences
LIVE_SYNTHESIS_IDS = {
    "q_oath_elendil",
    "q_namarie_1",
    "q_cirion_oath",
    "s_doors_durin",
    "s_elbereth_2",
    "s_cormallen_s",
}
LIVE_CORPUS = [entry for entry in CORPUS if entry["id"] in LIVE_SYNTHESIS_IDS]

# Regex catching primary stress erroneously placed after a word-initial onset glide/digraph
_MISPLACED_INITIAL_ONSET_STRESS_RE = re.compile(r"(?:^|\s)(?:j|kw|θ|ð|lh|ɾh|hw|ç)ˈ")


def _process_sentence(
    text: str, *, language: str, engine: str = "kokoro"
) -> tuple[str, str]:
    ipas: list[str] = []
    sylls: list[str] = []
    for word in text.split():
        ipa, syl = process_word(word, language=language, engine=engine)
        if ipa:
            ipas.append(ipa)
        if syl:
            sylls.append(syl)
    return " ".join(ipas), "  ".join(sylls)


@pytest.mark.parametrize("entry", CORPUS, ids=[e["id"] for e in CORPUS])
def test_sentence_corpus_g2p_and_syllables(entry: dict[str, Any]) -> None:
    """Every attested sentence matches its verified syllables, canonical IPA, and Kokoro IPA."""
    kokoro_ipa, syllables = _process_sentence(
        entry["text"], language=entry["language"], engine="kokoro"
    )
    canonical_ipa, _ = _process_sentence(
        entry["text"], language=entry["language"], engine="canonical"
    )

    assert syllables == entry["expected_syllables"]
    assert canonical_ipa == entry["expected_canonical_ipa"]
    assert kokoro_ipa == entry["expected_kokoro_ipa"]


@pytest.mark.parametrize("entry", CORPUS, ids=[e["id"] for e in CORPUS])
def test_sentence_corpus_kokoro_vocab_coverage(entry: dict[str, Any]) -> None:
    """Every emitted character across all 16 sentences stays strictly inside Kokoro's tokens.txt."""
    valid_tokens = get_valid_tokens()
    kokoro_ipa, _ = _process_sentence(
        entry["text"], language=entry["language"], engine="kokoro"
    )
    assert kokoro_ipa, f"Empty phoneme string for {entry['id']}"
    for ch in kokoro_ipa:
        assert ch in valid_tokens, (
            f"Character {ch!r} (U+{ord(ch):04X}) in sentence {entry['id']!r} "
            f"({kokoro_ipa!r}) is not a valid Kokoro token!"
        )


@pytest.mark.parametrize("entry", CORPUS, ids=[e["id"] for e in CORPUS])
def test_sentence_corpus_onset_stress_alignment(entry: dict[str, Any]) -> None:
    """Primary stress marks must precede onset glides/digraphs rather than splitting them."""
    kokoro_ipa, _ = _process_sentence(
        entry["text"], language=entry["language"], engine="kokoro"
    )
    match = _MISPLACED_INITIAL_ONSET_STRESS_RE.search(kokoro_ipa)
    assert match is None, (
        f"Misplaced stress after initial onset in {entry['id']!r}: "
        f"matched {match.group(0)!r} in {kokoro_ipa!r}"
    )


@pytest.mark.skipif(
    not _kokoro_runtime_available(),
    reason="Requires compiled kokoro-cli binary and local Kokoro v1.0 model.onnx",
)
@pytest.mark.parametrize("entry", LIVE_CORPUS, ids=[e["id"] for e in LIVE_CORPUS])
def test_sentence_corpus_live_kokoro_synthesis_health(
    tmp_path: Path, entry: dict[str, Any]
) -> None:
    """Synthesize real multi-clause Elvish sentences via kokoro-cli and verify WAV health & pacing."""
    repo_root = Path(__file__).resolve().parent.parent
    env = os.environ.copy()
    env["KOKORO_CLI_PATH"] = str(KOKORO_CLI_PATH)

    res = subprocess.run(
        [
            sys.executable,
            str(repo_root / "pronounce.py"),
            entry["text"],
            "--voice",
            "ef_dora",
            "--language",
            entry["language"],
        ],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert res.returncode == 0, f"pronounce.py failed on {entry['id']}: {res.stderr}"
    combined_err = res.stderr.lower()
    assert (
        "unmapped" not in combined_err
        and "not present in the model" not in combined_err
    ), f"kokoro-cli skipped phoneme(s) for {entry['id']}: {res.stderr}"

    wavs = list((tmp_path / "audio_outputs").glob("*_pronounce.wav"))
    assert len(wavs) == 1, f"Expected 1 WAV for {entry['id']}, got {wavs}"

    syl_count = sum(
        len(re.split(r"[.\-'\u2019]", w.strip(".,!?;:")))
        for w in entry["expected_syllables"].split()
        if w.strip(".,!?;:")
    )
    min_dur = max(0.8, syl_count * 0.10)
    max_dur = max(12.0, syl_count * 0.70)
    _, duration_s, _ = _assert_valid_wav(
        wavs[0], min_duration_s=min_dur, max_duration_s=max_dur
    )
    assert duration_s > 0.0
