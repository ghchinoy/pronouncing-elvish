"""Security, validation, caching, and eviction tests for g2p_service."""

import asyncio
import os
import subprocess
import time
from unittest.mock import MagicMock, patch

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

pytest.importorskip("arda.pron", reason="arda library required for g2p_service tests")

import g2p_service


def test_voice_allowlist_accepts_all_shorthands_and_canonical_ids():
    assert g2p_service._resolve_voice("sarah") == "af_sarah"
    assert g2p_service._resolve_voice("emma") == "bf_emma"
    assert g2p_service._resolve_voice("bf_emma") == "bf_emma"
    assert g2p_service._resolve_voice("LEWIS") == "bm_lewis"
    # Multi-language Romance voices recommended for Elvish monophthong & rhotic fidelity
    assert g2p_service._resolve_voice("dora") == "ef_dora"
    assert g2p_service._resolve_voice("ef_dora") == "ef_dora"
    assert g2p_service._resolve_voice("alex") == "em_alex"
    assert g2p_service._resolve_voice("sara") == "if_sara"
    assert g2p_service._resolve_voice("if_sara") == "if_sara"
    assert g2p_service._resolve_voice("nicola") == "im_nicola"
    assert g2p_service._resolve_voice("siwis") == "ff_siwis"
    # Every canonical value must be a valid Kokoro v1.0 voice identifier
    for canonical in set(g2p_service.VOICE_MAP.values()):
        assert canonical in g2p_service.VOICE_MAP
        assert g2p_service.VOICE_MAP[canonical] == canonical


def test_voice_allowlist_rejects_arbitrary_flags_or_unknown_voices():
    with pytest.raises(HTTPException) as exc:
        g2p_service._resolve_voice("--out=/tmp/pwn.wav")
    assert exc.value.status_code == 400

    with pytest.raises(HTTPException) as exc2:
        g2p_service._resolve_voice("unknown_voice")
    assert exc2.value.status_code == 400


def test_text_and_phoneme_length_bounds():
    # 2000 chars (well above Namarie ~900 chars) is accepted by schema
    long_passage = "Namárië " * 200  # 1600 chars
    req = g2p_service.G2PRequest(text=long_passage)
    assert len(req.text) == 1600

    # Over 2000 chars rejected
    with pytest.raises(ValidationError):
        g2p_service.G2PRequest(text="a" * 2001)

    # Over 2500 chars override_phonemes rejected
    with pytest.raises(ValidationError):
        g2p_service.G2PRequest(text="Namárië", override_phonemes="a" * 2501)


def test_override_phonemes_rejects_leading_hyphen():
    with pytest.raises(HTTPException) as exc:
        asyncio.run(
            g2p_service.convert_g2p(
                g2p_service.G2PRequest(text="Namárië", override_phonemes="--help")
            )
        )
    assert exc.value.status_code == 400


def test_get_audio_rejects_path_traversal_and_invalid_names():
    for bad_name in [
        "../etc/passwd",
        "foo.wav",
        "a" * 31 + ".wav",
        "zzzz" * 8 + ".wav",
    ]:
        with pytest.raises(HTTPException) as exc:
            asyncio.run(g2p_service.get_audio(bad_name))
        assert exc.value.status_code == 400


def test_content_addressed_cache_hit_and_double_dash_separator(tmp_path, monkeypatch):
    monkeypatch.setattr(g2p_service, "AUDIO_CACHE_DIR", str(tmp_path))
    fake_cli = tmp_path / "kokoro-cli"
    fake_cli.write_text("#!/bin/sh\n", encoding="utf-8")
    monkeypatch.setenv("KOKORO_CLI_PATH", str(fake_cli))

    captured_cmds = []

    def fake_run(cmd, **kwargs):
        captured_cmds.append((cmd, kwargs))
        out_idx = cmd.index("--out") + 1
        with open(cmd[out_idx], "wb") as f:
            f.write(b"RIFF\x00\x00\x00\x00WAVEfmt ")
        return MagicMock(returncode=0)

    with patch("g2p_service.subprocess.run", side_effect=fake_run):
        req = g2p_service.G2PRequest(text="Namárië", voice="emma", speed=0.8)
        res1 = asyncio.run(g2p_service.convert_g2p(req))
        res2 = asyncio.run(g2p_service.convert_g2p(req))

    # Subprocess called once; second identical request served from WAV cache
    assert len(captured_cmds) == 1
    cmd, kwargs = captured_cmds[0]
    assert "--" in cmd
    assert cmd[cmd.index("--") + 1] == res1.phonemes
    assert cmd[cmd.index("--voice") + 1] == "bf_emma"
    assert kwargs["timeout"] == g2p_service.SUBPROCESS_TIMEOUT_SECONDS
    assert res1.audio_url == res2.audio_url


def test_subprocess_timeout_returns_504(tmp_path, monkeypatch):
    monkeypatch.setattr(g2p_service, "AUDIO_CACHE_DIR", str(tmp_path))
    fake_cli = tmp_path / "kokoro-cli"
    fake_cli.write_text("#!/bin/sh\n", encoding="utf-8")
    monkeypatch.setenv("KOKORO_CLI_PATH", str(fake_cli))

    with (
        patch(
            "g2p_service.subprocess.run",
            side_effect=subprocess.TimeoutExpired(cmd=["kokoro-cli"], timeout=45),
        ),
        pytest.raises(HTTPException) as exc,
    ):
        asyncio.run(g2p_service.convert_g2p(g2p_service.G2PRequest(text="Isildur")))
    assert exc.value.status_code == 504


def test_audio_cache_eviction_removes_expired_files(tmp_path):
    old_file = tmp_path / ("a" * 32 + ".wav")
    fresh_file = tmp_path / ("b" * 32 + ".wav")
    old_file.write_bytes(b"old")
    fresh_file.write_bytes(b"fresh")

    now = time.time()
    os.utime(old_file, (now - 3600, now - 3600))
    os.utime(fresh_file, (now, now))

    g2p_service._evict_audio_cache(str(tmp_path), now=now)
    assert not old_file.exists()
    assert fresh_file.exists()


def test_rate_limiter_enforces_window(monkeypatch):
    monkeypatch.setattr(g2p_service, "RATE_LIMIT_REQUESTS", 2)
    monkeypatch.setattr(g2p_service, "RATE_LIMIT_WINDOW_SECONDS", 60)
    g2p_service._rate_limit_buckets.clear()

    assert g2p_service._check_rate_limit("203.0.113.10", now=100.0) is True
    assert g2p_service._check_rate_limit("203.0.113.10", now=101.0) is True
    assert g2p_service._check_rate_limit("203.0.113.10", now=102.0) is False
    # After window expires, caller is allowed again
    assert g2p_service._check_rate_limit("203.0.113.10", now=161.0) is True


def test_speed_rejects_nan_and_inf():
    for bad_speed in (float("nan"), float("inf"), float("-inf")):
        with pytest.raises(ValidationError):
            g2p_service.G2PRequest(text="Namárië", speed=bad_speed)


def test_client_ip_resists_xff_spoofing(monkeypatch):
    fake_request = MagicMock()
    fake_request.headers = {"x-forwarded-for": "198.51.100.99, 203.0.113.42"}
    fake_request.client = MagicMock(host="127.0.0.1")

    # Without Cloud Run / proxy trust marker, ignore spoofable X-Forwarded-For
    monkeypatch.delenv("K_SERVICE", raising=False)
    monkeypatch.delenv("G2P_TRUST_PROXY", raising=False)
    assert g2p_service._client_ip(fake_request) == "127.0.0.1"

    # On Cloud Run, use the rightmost proxy-appended IP, never the spoofed leftmost IP
    monkeypatch.setenv("K_SERVICE", "elvish-g2p-tts-api")
    assert g2p_service._client_ip(fake_request) == "203.0.113.42"


def test_version_parity():
    import pronounce

    assert g2p_service.app.version == pronounce.__version__
