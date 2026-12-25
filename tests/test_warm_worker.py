"""
tests/test_warm_worker.py

Hermetic lifecycle, protocol, error-recovery, timeout, and fallback tests for
`g2p_service.KokoroWarmWorker` (`kokoro-cli serve` JSON-lines contract, v0.3.0+).
"""

from __future__ import annotations

import asyncio
import stat
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from fastapi import HTTPException

pytest.importorskip("arda.pron", reason="arda library required for warm worker tests")

import g2p_service


def _write_mock_serve_cli(path: Path, body: str) -> Path:
    script = f"#!{sys.executable}\n{body}"
    path.write_text(script, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IEXEC)
    return path


MOCK_SERVE_CLI = """
import json, os, sys, time

if len(sys.argv) < 2 or sys.argv[1] != "serve":
    sys.stderr.write("unsupported subcommand\\n")
    sys.exit(2)

# Emit human-readable engine status before RESULT ready (just like kokoro-rs)
print("  -> [Ort] Loading model.onnx...", flush=True)
print("RESULT " + json.dumps({"kind": "ready", "id": "ready", "ok": True, "load_ms": 12.3, "sample_rate": 24000}), flush=True)

for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    req = json.loads(line)
    rid = req.get("id", "")
    text = req.get("text", "")
    if "TRIGGER_ERROR" in text:
        print("RESULT " + json.dumps({"kind": "synth", "id": rid, "ok": False, "error": "synthetic failure"}), flush=True)
        continue
    if "TRIGGER_HANG" in text:
        time.sleep(5.0)
        continue
    with open(req["out"], "wb") as f:
        f.write(b"RIFF\\x00\\x00\\x00\\x00WAVEfmt " + str(os.getpid()).encode())
    print("RESULT " + json.dumps({"kind": "synth", "id": rid, "ok": True, "total_ms": 5.1, "audio_s": 0.5, "sample_rate": 24000, "pid": os.getpid()}), flush=True)
"""


def test_warm_worker_reuses_single_process_across_requests(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cli = _write_mock_serve_cli(tmp_path / "mock-kokoro", MOCK_SERVE_CLI)
    worker = g2p_service.KokoroWarmWorker()
    monkeypatch.setattr(g2p_service, "_warm_worker", worker)
    monkeypatch.setattr(g2p_service, "AUDIO_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setenv("KOKORO_CLI_PATH", str(cli))
    monkeypatch.setenv("KOKORO_WARM_WORKER", "1")

    try:
        r1 = asyncio.run(
            g2p_service.convert_g2p(
                g2p_service.G2PRequest(text="Namárië", voice="ef_dora")
            )
        )
        assert worker.status() == "running"
        pid1 = worker._proc.pid if worker._proc else None
        assert pid1 is not None

        r2 = asyncio.run(
            g2p_service.convert_g2p(
                g2p_service.G2PRequest(text="Isildur", voice="if_sara")
            )
        )
        pid2 = worker._proc.pid if worker._proc else None
        assert pid2 == pid1, (
            "Warm worker should reuse the same child PID across requests"
        )
        assert r1.audio_url != r2.audio_url
        assert (tmp_path / "cache" / r1.audio_url.rsplit("/", 1)[-1]).is_file()
        assert (tmp_path / "cache" / r2.audio_url.rsplit("/", 1)[-1]).is_file()
    finally:
        worker.close()
    assert worker.status() == "idle"


def test_warm_worker_survives_per_request_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cli = _write_mock_serve_cli(tmp_path / "mock-kokoro", MOCK_SERVE_CLI)
    worker = g2p_service.KokoroWarmWorker()
    monkeypatch.setattr(g2p_service, "_warm_worker", worker)
    monkeypatch.setattr(g2p_service, "AUDIO_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setenv("KOKORO_CLI_PATH", str(cli))
    monkeypatch.setenv("KOKORO_WARM_WORKER", "1")

    try:
        asyncio.run(
            g2p_service.convert_g2p(g2p_service.G2PRequest(text="Aman", voice="dora"))
        )
        pid_before = worker._proc.pid if worker._proc else None

        with pytest.raises(HTTPException) as exc:
            asyncio.run(
                g2p_service.convert_g2p(
                    g2p_service.G2PRequest(
                        text="Aman", override_phonemes="TRIGGER_ERROR", voice="dora"
                    )
                )
            )
        assert exc.value.status_code == 500
        # Worker stayed alive with the same PID and handles the next request cleanly
        assert worker._proc is not None and worker._proc.pid == pid_before
        ok = asyncio.run(
            g2p_service.convert_g2p(g2p_service.G2PRequest(text="Varda", voice="dora"))
        )
        assert ok.status == "success"
    finally:
        worker.close()


def test_warm_worker_timeout_returns_504_and_restarts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cli = _write_mock_serve_cli(tmp_path / "mock-kokoro", MOCK_SERVE_CLI)
    worker = g2p_service.KokoroWarmWorker()
    monkeypatch.setattr(g2p_service, "_warm_worker", worker)
    monkeypatch.setattr(g2p_service, "AUDIO_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setattr(g2p_service, "SUBPROCESS_TIMEOUT_SECONDS", 0.3)
    monkeypatch.setenv("KOKORO_CLI_PATH", str(cli))
    monkeypatch.setenv("KOKORO_WARM_WORKER", "1")

    try:
        asyncio.run(
            g2p_service.convert_g2p(g2p_service.G2PRequest(text="Aman", voice="dora"))
        )
        pid_before = worker._proc.pid if worker._proc else None

        with pytest.raises(HTTPException) as exc:
            asyncio.run(
                g2p_service.convert_g2p(
                    g2p_service.G2PRequest(
                        text="Aman", override_phonemes="TRIGGER_HANG", voice="dora"
                    )
                )
            )
        assert exc.value.status_code == 504
        assert worker._proc is None

        # Next request automatically spawns a fresh worker PID
        recovered = asyncio.run(
            g2p_service.convert_g2p(g2p_service.G2PRequest(text="Varda", voice="dora"))
        )
        assert recovered.status == "success"
        assert worker._proc is not None and worker._proc.pid != pid_before
    finally:
        worker.close()


def test_warm_worker_falls_back_to_speak_when_serve_unsupported(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    legacy_cli = _write_mock_serve_cli(
        tmp_path / "legacy-kokoro", "import sys\nsys.exit(2)\n"
    )
    worker = g2p_service.KokoroWarmWorker()
    monkeypatch.setattr(g2p_service, "_warm_worker", worker)
    monkeypatch.setattr(g2p_service, "AUDIO_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setenv("KOKORO_CLI_PATH", str(legacy_cli))
    monkeypatch.setenv("KOKORO_WARM_WORKER", "auto")

    calls: list[list[str]] = []

    def fake_run(cmd: list[str], **_kwargs: object) -> MagicMock:
        calls.append(cmd)
        out_idx = cmd.index("--out") + 1
        with open(cmd[out_idx], "wb") as f:
            f.write(b"RIFF\x00\x00\x00\x00WAVEfmt ")
        return MagicMock(returncode=0)

    try:
        with patch("g2p_service.subprocess.run", side_effect=fake_run):
            res = asyncio.run(
                g2p_service.convert_g2p(
                    g2p_service.G2PRequest(text="Isildur", voice="ef_dora")
                )
            )
        assert res.status == "success"
        assert worker.status() == "fallback"
        assert len(calls) == 1 and calls[0][1] == "speak"
    finally:
        worker.close()
