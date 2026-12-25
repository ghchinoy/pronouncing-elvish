"""
tests/test_bakeoff_smoke.py

Hermetic smoke tests for `tools/bakeoff/generate_bakeoff.py` and
`tools/bakeoff/tally_scores.py`. Verifies bundle generation, blind-test
hardening (anonymized filenames/DOM, -16 LUFS loudnorm, hidden stats),
`noindex` / favicon hygiene, reviewer UX (auto-pause, localStorage, dual
counter), the `./submit-hook.js` + `window.MITHLOND_BAKEOFF_SUBMIT` contract,
and ballot tallying without requiring real TTS binaries or ONNX weights.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

pytest.importorskip("arda.pron", reason="arda library required for bakeoff smoke tests")

from tools.bakeoff import generate_bakeoff, tally_scores


def _setup_fake_clis(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fake_kokoro = tmp_path / "kokoro-cli"
    fake_moonshine = tmp_path / "moonshine"
    fake_kokoro.write_text("#!/bin/sh\n", encoding="utf-8")
    fake_moonshine.write_text("#!/bin/sh\n", encoding="utf-8")
    monkeypatch.setenv("KOKORO_CLI_PATH", str(fake_kokoro))
    monkeypatch.setenv("MOONSHINE_CLI_PATH", str(fake_moonshine))
    monkeypatch.setenv("MOONSHINE_LIB_DIR", str(tmp_path))
    monkeypatch.setenv("MOONSHINE_TTS_CACHE", str(tmp_path))
    monkeypatch.setenv("MOONSHINE_TTS_DATA", str(tmp_path))


def test_generate_bakeoff_mp3_blind_hardened_hermetic(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify default MP3 bundle anonymization, loudnorm, UX controls, and submit hook."""
    _setup_fake_clis(tmp_path, monkeypatch)
    out_dir = tmp_path / "bakeoff"
    ffmpeg_calls: list[list[str]] = []

    def fake_run(cmd: list[str], **_kwargs: object) -> MagicMock:
        if cmd[0] == "ffmpeg":
            ffmpeg_calls.append(cmd)
            Path(cmd[-1]).write_bytes(b"ID3\x03\x00fake-mp3")
            return MagicMock(returncode=0, stdout="", stderr="")
        if "--out" in cmd:
            out_path = Path(cmd[cmd.index("--out") + 1])
        elif "-o" in cmd:
            out_path = Path(cmd[cmd.index("-o") + 1])
        else:
            raise AssertionError(f"Unexpected command in mock: {cmd}")
        out_path.write_bytes(b"RIFF\x00\x00\x00\x00WAVEfmt ")
        return MagicMock(
            returncode=0,
            stdout="stats: load=180ms synth=40ms rtf=28.0x\n",
            stderr="",
        )

    with patch("tools.bakeoff.generate_bakeoff.subprocess.run", side_effect=fake_run):
        index_path = generate_bakeoff.main(
            output_dir=str(out_dir), skip_benchmarks=True
        )

    expected_count = len(generate_bakeoff.PHRASES) * len(generate_bakeoff.CONTENDERS)
    assert index_path == out_dir / "index.html"
    assert index_path.is_file()

    # 1. Anonymized filenames only (no engine/voice names in filenames)
    mp3s = sorted(p.name for p in out_dir.glob("*.mp3"))
    assert len(mp3s) == expected_count
    assert len(list(out_dir.glob("*.wav"))) == 0
    for name in mp3s:
        assert re.fullmatch(r"(wb[1-5]|s[12])_s0[1-7]\.mp3", name), name

    # 2. Loudness normalization (-16 LUFS) invoked on every clip
    assert len(ffmpeg_calls) == expected_count
    assert all(generate_bakeoff.LOUDNORM_FILTER in c for c in ffmpeg_calls)

    # 3. HTML hygiene, zero DOM leakage, reviewer UX, and async-safe submit hook
    html_text = index_path.read_text(encoding="utf-8")
    dom_before_script = html_text.split("<script>", 1)[0]
    assert '<meta name="robots" content="noindex, nofollow">' in dom_before_script
    assert 'href="/favicon.svg"' in dom_before_script
    assert "ganalytics.js" not in html_text
    assert "data-contender=" not in dom_before_script
    assert "kokoro_us_bella" not in dom_before_script
    assert "kokoro_es_dora" not in dom_before_script
    assert "kokoro_blend_dora_emma" not in dom_before_script
    assert "ef_dora:0.8,bf_emma:0.2" not in dom_before_script
    assert "piper_uk_cori" not in dom_before_script
    assert "cold " not in dom_before_script
    assert "RMS " not in dom_before_script

    assert '<script type="module" src="./submit-hook.js"></script>' in html_text
    assert "window.MITHLOND_BAKEOFF_SUBMIT" in html_text
    assert "registerBakeoffSubmit" in html_text
    assert "localStorage" in html_text
    assert "Rated 0/49" in html_text
    assert "other.pause()" in html_text

    # 4. Manifest schema v1
    manifest = json.loads((out_dir / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["schema_version"] == 1
    assert manifest["audio_format"] == "mp3"
    assert manifest["loudnorm"] == generate_bakeoff.LOUDNORM_FILTER
    assert len(manifest["phrases"]) == len(generate_bakeoff.PHRASES)


def test_generate_bakeoff_wav_no_loudnorm_hermetic(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify --format wav --no-loudnorm works without invoking ffmpeg."""
    _setup_fake_clis(tmp_path, monkeypatch)
    out_dir = tmp_path / "bakeoff_wav"

    def fake_run(cmd: list[str], **_kwargs: object) -> MagicMock:
        assert cmd[0] != "ffmpeg", "ffmpeg should not be called for raw wav"
        out_path = Path(
            cmd[cmd.index("--out") + 1] if "--out" in cmd else cmd[cmd.index("-o") + 1]
        )
        out_path.write_bytes(b"RIFF\x00\x00\x00\x00WAVEfmt ")
        return MagicMock(returncode=0, stdout="", stderr="")

    with patch("tools.bakeoff.generate_bakeoff.subprocess.run", side_effect=fake_run):
        generate_bakeoff.main(
            output_dir=str(out_dir),
            audio_format="wav",
            skip_benchmarks=True,
            loudnorm=False,
        )

    expected_count = len(generate_bakeoff.PHRASES) * len(generate_bakeoff.CONTENDERS)
    wavs = sorted(p.name for p in out_dir.glob("*.wav"))
    assert len(wavs) == expected_count
    assert all(re.fullmatch(r"(wb[1-5]|s[12])_s0[1-7]\.wav", w) for w in wavs)


def test_tally_scores_aggregates_and_filters_revealed(tmp_path: Path) -> None:
    """Verify tally_scores ranks contenders and honors --blind-only filtering."""
    b1 = {
        "schema_version": 1,
        "bakeoff_id": "pronouncing-elvish-nrc",
        "revealed_before_export": False,
        "reviewer": {"name": "SME-1", "notes": "Crisp dental fricatives"},
        "phrases": [
            {
                "phrase_id": "wb5_elbereth",
                "text": "A Elbereth Gilthoniel",
                "winner": "piper_uk_alba",
                "ratings": {"piper_uk_alba": 5, "kokoro_us_bella": 3},
            }
        ],
    }
    b2 = {
        "schema_version": 1,
        "bakeoff_id": "pronouncing-elvish-nrc",
        "revealed_before_export": True,
        "reviewer": {"name": "SME-2", "notes": ""},
        "phrases": [
            {
                "phrase_id": "wb5_elbereth",
                "text": "A Elbereth Gilthoniel",
                "winner": "kokoro_us_bella",
                "ratings": {"piper_uk_alba": 2, "kokoro_us_bella": 5},
            }
        ],
    }
    (tmp_path / "b1.json").write_text(json.dumps(b1), encoding="utf-8")
    (tmp_path / "b2.json").write_text(json.dumps(b2), encoding="utf-8")

    ballots = tally_scores.load_ballots([tmp_path])
    assert len(ballots) == 2

    blind = tally_scores.summarize_ballots(ballots, blind_only=True)
    assert blind["included_ballots"] == 1
    assert blind["excluded_revealed"] == 1
    assert blind["leaderboard"][0]["contender_id"] == "piper_uk_alba"
    assert blind["leaderboard"][0]["wins"] == 1
    assert blind["leaderboard"][0]["mean_rating"] == 5.0

    md = tally_scores.render_markdown(blind)
    assert "# Elvish TTS Bake-Off Tally" in md
    assert "`piper_uk_alba`" in md
    assert "Crisp dental fricatives" in md


def test_tally_scores_firestore_rest_decode_pagination_and_archive(
    tmp_path: Path,
) -> None:
    """Verify Firestore REST v1 value decoding, pagination, and local JSON archival."""
    page1 = {
        "documents": [
            {
                "name": "projects/p/databases/d/documents/tts_bakeoff_submissions/uid-alpha",
                "fields": {
                    "schema_version": {"integerValue": "1"},
                    "bakeoff_id": {"stringValue": "pronouncing-elvish-nrc"},
                    "revealed_before_export": {"booleanValue": False},
                    "rated_count": {"integerValue": "2"},
                    "updated_at": {"timestampValue": "2026-12-24T17:00:00Z"},
                    "reviewer": {
                        "mapValue": {
                            "fields": {
                                "name": {"stringValue": "Colleague A"},
                                "notes": {"stringValue": "Great vowel purity"},
                            }
                        }
                    },
                    "phrases": {
                        "arrayValue": {
                            "values": [
                                {
                                    "mapValue": {
                                        "fields": {
                                            "phrase_id": {"stringValue": "wb2_namarie"},
                                            "text": {"stringValue": "Namárië"},
                                            "winner": {"stringValue": "kokoro_uk_emma"},
                                            "ratings": {
                                                "mapValue": {
                                                    "fields": {
                                                        "kokoro_uk_emma": {
                                                            "integerValue": "5"
                                                        },
                                                        "piper_uk_alba": {
                                                            "integerValue": "4"
                                                        },
                                                    }
                                                }
                                            },
                                        }
                                    }
                                }
                            ]
                        }
                    },
                },
            }
        ],
        "nextPageToken": "tok-2",
    }
    page2 = {
        "documents": [
            {
                "name": "projects/p/databases/d/documents/tts_bakeoff_submissions/uid-beta",
                "fields": {
                    "schema_version": {"integerValue": "1"},
                    "revealed_before_export": {"booleanValue": False},
                    "phrases": {
                        "arrayValue": {
                            "values": [
                                {
                                    "mapValue": {
                                        "fields": {
                                            "phrase_id": {"stringValue": "wb2_namarie"},
                                            "text": {"stringValue": "Namárië"},
                                            "winner": {"nullValue": None},
                                            "ratings": {
                                                "mapValue": {
                                                    "fields": {
                                                        "kokoro_uk_emma": {
                                                            "doubleValue": 4.0
                                                        },
                                                    }
                                                }
                                            },
                                        }
                                    }
                                }
                            ]
                        }
                    },
                },
            }
        ]
    }
    responses: list[object] = [page1, page2]
    seen_urls: list[str] = []

    class _FakeResp:
        def __init__(self, payload: object) -> None:
            self._data = json.dumps(payload).encode("utf-8")

        def read(self) -> bytes:
            return self._data

        def __enter__(self) -> _FakeResp:
            return self

        def __exit__(self, *_exc: object) -> None:
            return None

    def fake_urlopen(req: object, timeout: int = 30) -> _FakeResp:
        assert timeout == 30
        seen_urls.append(req.full_url)  # type: ignore[attr-defined]
        return _FakeResp(responses.pop(0))

    with patch(
        "tools.bakeoff.tally_scores.urllib.request.urlopen", side_effect=fake_urlopen
    ):
        ballots = tally_scores.fetch_firestore_ballots(
            project="p", database="d", collection="tts_bakeoff_submissions", token="tok"
        )

    assert len(seen_urls) == 2
    assert "pageToken=tok-2" in seen_urls[1]
    assert len(ballots) == 2
    assert ballots[0]["uid"] == "uid-alpha"
    assert ballots[1]["uid"] == "uid-beta"

    saved = tally_scores.save_ballots_to_dir(ballots, tmp_path / "archive")
    assert [p.name for p in saved] == ["uid-alpha.json", "uid-beta.json"]

    summary = tally_scores.summarize_ballots(ballots, blind_only=True)
    assert summary["included_ballots"] == 2
    assert summary["leaderboard"][0]["contender_id"] == "kokoro_uk_emma"
    assert summary["leaderboard"][0]["wins"] == 1
    assert summary["leaderboard"][0]["mean_rating"] == 4.5
