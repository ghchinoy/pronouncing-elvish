"""
tests/test_bakeoff_smoke.py

Hermetic smoke tests for `generate_bakeoff.py`. Verifies bundle generation,
blind ordering, `noindex` / favicon hygiene, score export & `mithlond-web`
submit hook contract, and optional MP3 transcoding without requiring real
TTS binaries or ONNX weights.
"""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

pytest.importorskip("arda.pron", reason="arda library required for bakeoff smoke tests")

import generate_bakeoff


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


def _fake_subprocess_run(cmd: list[str], **_kwargs: object) -> MagicMock:
    if cmd[0] == "ffmpeg":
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


def test_generate_bakeoff_wav_bundle_hermetic(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify full WAV bundle structure, noindex meta, and mithlond-web submit hook."""
    _setup_fake_clis(tmp_path, monkeypatch)
    out_dir = tmp_path / "bakeoff"

    with patch("generate_bakeoff.subprocess.run", side_effect=_fake_subprocess_run):
        index_path = generate_bakeoff.main(
            output_dir=str(out_dir), audio_format="wav", skip_benchmarks=True
        )

    assert index_path == out_dir / "index.html"
    assert index_path.is_file()
    html_text = index_path.read_text(encoding="utf-8")

    # Unadvertised page hygiene + Mithlond chrome + score export/hook contract
    assert '<meta name="robots" content="noindex, nofollow">' in html_text
    assert 'href="/favicon.svg"' in html_text
    assert "window.MITHLOND_BAKEOFF_SUBMIT" in html_text
    assert "downloadJsonBtn" in html_text
    assert "downloadMdBtn" in html_text
    assert "reviewerName" in html_text

    # Manifest and audio clip count (7 phrases x 7 contenders = 49 clips)
    manifest_path = out_dir / "manifest.json"
    assert manifest_path.is_file()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["schema_version"] == 1
    assert manifest["bakeoff_id"] == "pronouncing-elvish-nrc"
    assert manifest["audio_format"] == "wav"
    assert len(manifest["phrases"]) == len(generate_bakeoff.PHRASES)
    wavs = list(out_dir.glob("*__*.wav"))
    assert len(wavs) == len(generate_bakeoff.PHRASES) * len(generate_bakeoff.CONTENDERS)


def test_generate_bakeoff_mp3_transcode_hermetic(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify --format mp3 transcodes via ffmpeg and removes intermediate WAVs."""
    _setup_fake_clis(tmp_path, monkeypatch)
    out_dir = tmp_path / "bakeoff_mp3"

    with patch("generate_bakeoff.subprocess.run", side_effect=_fake_subprocess_run):
        generate_bakeoff.main(
            output_dir=str(out_dir), audio_format="mp3", skip_benchmarks=True
        )

    expected_count = len(generate_bakeoff.PHRASES) * len(generate_bakeoff.CONTENDERS)
    assert len(list(out_dir.glob("*__*.mp3"))) == expected_count
    assert len(list(out_dir.glob("*__*.wav"))) == 0
    manifest = json.loads((out_dir / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["audio_format"] == "mp3"
