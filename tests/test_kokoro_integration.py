"""
tests/test_kokoro_integration.py

End-to-end integration tests validating the compiled `kokoro-cli` binary and
local Kokoro v1.0 ONNX model against `pronounce.py` and `g2p_service.py`.

Automatically skips when `kokoro-cli` or the local Kokoro v1.0 model is absent
so CI stays fully hermetic without requiring ONNX weights or a Rust build.
"""

from __future__ import annotations

import asyncio
import math
import os
import struct
import subprocess
import sys
import wave
from pathlib import Path

import pytest

pytest.importorskip("arda.pron", reason="arda library required for integration tests")

KOKORO_CLI_PATH = Path(
    os.environ.get(
        "KOKORO_CLI_PATH",
        os.path.expanduser("~/projects/kokoro-rs/target/release/kokoro-cli"),
    )
)
KOKORO_MODEL_PATH = (
    Path(
        os.environ.get(
            "KOKORO_MODEL_DIR",
            os.path.expanduser("~/.local/share/kokoro/models/v1.0"),
        )
    )
    / "model.onnx"
)


def _kokoro_runtime_available() -> bool:
    try:
        return KOKORO_CLI_PATH.is_file() and KOKORO_MODEL_PATH.is_file()
    except PermissionError:
        return False


pytestmark = pytest.mark.skipif(
    not _kokoro_runtime_available(),
    reason=(
        "Requires compiled kokoro-cli binary and local Kokoro v1.0 model.onnx "
        "(skipped in hermetic CI)"
    ),
)

WORKBOOK_PHRASES = [
    ("Elen síla lúmenn' omentielvo", "af_bella"),
    ("Namárië", "af_sarah"),
    ("Lasto beth lammen", "am_adam"),
    ("Aurë entuluva", "am_michael"),
    ("A Elbereth Gilthoniel", "af_nicole"),
]


def _assert_valid_wav(
    wav_path: Path,
    *,
    min_duration_s: float = 0.25,
    max_duration_s: float = 12.0,
) -> tuple[int, float, float]:
    """Verify RIFF/WAVE integrity, non-silent 16-bit mono 24 kHz PCM, and audio health."""
    assert wav_path.is_file(), f"Expected WAV file at {wav_path}"
    assert wav_path.stat().st_size > 44, f"WAV file is empty/header-only: {wav_path}"

    with wave.open(str(wav_path), "rb") as wf:
        channels = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        framerate = wf.getframerate()
        nframes = wf.getnframes()
        raw = wf.readframes(nframes)

    assert channels == 1, f"Expected mono WAV, got {channels} channels"
    assert sampwidth == 2, f"Expected 16-bit PCM, got {sampwidth * 8}-bit"
    assert framerate == 24000, f"Expected 24000 Hz sample rate, got {framerate} Hz"
    assert nframes > 2400, f"Audio unexpectedly short ({nframes} frames)"

    samples = struct.unpack(f"<{nframes}h", raw)
    rms = math.sqrt(sum(s * s for s in samples) / nframes)
    duration_s = nframes / framerate
    assert rms > 100.0, f"Synthesized WAV appears silent (RMS={rms:.2f})"
    assert min_duration_s <= duration_s <= max_duration_s, (
        f"Synthesized WAV duration {duration_s:.2f}s outside expected "
        f"[{min_duration_s:.2f}s, {max_duration_s:.2f}s]"
    )

    # Guard against hard clipping (allow at most a tiny transient fraction)
    clipped = sum(1 for s in samples if abs(s) >= 32767)
    clip_ratio = clipped / nframes
    assert clip_ratio < 0.005, (
        f"Synthesized WAV exhibits hard clipping ({clipped}/{nframes} samples, {clip_ratio:.3%})"
    )

    # Guard against mostly-silence / dead-air audio (20 ms frames above noise floor)
    frame_len = framerate // 50  # 480 samples = 20 ms
    total_windows = max(1, nframes // frame_len)
    active_windows = 0
    for start in range(0, total_windows * frame_len, frame_len):
        win = samples[start : start + frame_len]
        win_rms = math.sqrt(sum(s * s for s in win) / len(win))
        if win_rms > 150.0:
            active_windows += 1
    active_ratio = active_windows / total_windows
    assert active_ratio >= 0.25, (
        f"Synthesized WAV has excessive silence (active_ratio={active_ratio:.2%})"
    )

    return nframes, duration_s, rms


def test_kokoro_cli_version_is_at_least_0_3_0():
    """Confirm the compiled kokoro-cli binary meets the pinned v0.3.0 floor (serve + voice blending)."""
    res = subprocess.run(
        [str(KOKORO_CLI_PATH), "--version"],
        capture_output=True,
        text=True,
        check=True,
        timeout=10,
    )
    version_str = res.stdout.strip().split()[-1]
    parts = tuple(int(p) for p in version_str.split(".")[:3])
    assert parts >= (0, 3, 0), f"Expected kokoro-cli >= 0.3.0, got {res.stdout!r}"


@pytest.mark.parametrize("phrase,voice", WORKBOOK_PHRASES)
def test_pronounce_cli_synthesizes_workbook_phrases(
    tmp_path: Path, phrase: str, voice: str
):
    """Run pronounce.py end-to-end against real kokoro-cli for each workbook phrase."""
    repo_root = Path(__file__).resolve().parent.parent
    env = os.environ.copy()
    env["KOKORO_CLI_PATH"] = str(KOKORO_CLI_PATH)

    res = subprocess.run(
        [sys.executable, str(repo_root / "pronounce.py"), phrase, "--voice", voice],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=45,
    )
    assert res.returncode == 0, f"pronounce.py failed: {res.stderr}\n{res.stdout}"
    combined_err = res.stderr.lower()
    assert (
        "unmapped" not in combined_err
        and "not present in the model" not in combined_err
    ), f"kokoro-cli skipped phoneme(s) for {phrase!r}: {res.stderr}"

    wavs = list((tmp_path / "audio_outputs").glob("*_pronounce.wav"))
    assert len(wavs) == 1, f"Expected 1 output WAV, found {wavs}"
    _assert_valid_wav(wavs[0])


def test_g2p_service_end_to_end_synthesis_and_cache(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """Exercise g2p_service.py synthesis, audio retrieval, cache hit, and override_phonemes."""
    import g2p_service

    monkeypatch.setattr(g2p_service, "AUDIO_CACHE_DIR", str(tmp_path))
    monkeypatch.setenv("KOKORO_CLI_PATH", str(KOKORO_CLI_PATH))

    # 1. Cache miss: synthesizes real WAV via kokoro-cli with shorthand voice & custom speed
    req = g2p_service.G2PRequest(text="Namárië", voice="sarah", speed=0.95)
    resp1 = asyncio.run(g2p_service.convert_g2p(req))
    assert resp1.phonemes == "naˈmaːɾiɛ"
    assert resp1.canonical_phonemes == "naˈmaːriɛ"
    assert resp1.audio_url.startswith("/api/audio/")

    filename = resp1.audio_url.rsplit("/", 1)[-1]
    wav_path = tmp_path / filename
    _assert_valid_wav(wav_path)
    ino_first = wav_path.stat().st_ino

    # 2. Serving endpoint returns the generated WAV file cleanly
    file_resp = asyncio.run(g2p_service.get_audio(filename))
    assert Path(file_resp.path) == wav_path

    # 3. Cache hit: second identical request reuses the cached WAV without invoking kokoro-cli
    def _fail_if_called(*_args: object, **_kwargs: object) -> object:
        raise AssertionError("kokoro-cli should not be invoked on a cache hit")

    with monkeypatch.context() as cache_ctx:
        cache_ctx.setattr(g2p_service.subprocess, "run", _fail_if_called)
        resp2 = asyncio.run(g2p_service.convert_g2p(req))
    assert resp2.audio_url == resp1.audio_url
    assert wav_path.stat().st_ino == ino_first

    # 4. Explicit override_phonemes path synthesizes cleanly through kokoro-cli
    override_req = g2p_service.G2PRequest(
        text="A Elbereth Gilthoniel",
        voice="af_nicole",
        override_phonemes="a ˈɛlbɛɾɛθ ɡilˈθɔniɛl",
    )
    override_resp = asyncio.run(g2p_service.convert_g2p(override_req))
    override_wav = tmp_path / override_resp.audio_url.rsplit("/", 1)[-1]
    _assert_valid_wav(override_wav)


def test_g2p_service_live_warm_worker_reuse(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """Verify g2p_service runs a single persistent `kokoro-cli serve` worker across requests."""
    import g2p_service

    worker = g2p_service.KokoroWarmWorker()
    monkeypatch.setattr(g2p_service, "_warm_worker", worker)
    monkeypatch.setattr(g2p_service, "AUDIO_CACHE_DIR", str(tmp_path))
    monkeypatch.setenv("KOKORO_CLI_PATH", str(KOKORO_CLI_PATH))
    monkeypatch.setenv("KOKORO_WARM_WORKER", "1")

    try:
        r1 = asyncio.run(
            g2p_service.convert_g2p(
                g2p_service.G2PRequest(
                    text="Namárië!", voice="ef_dora", language="quenya", speed=0.9
                )
            )
        )
        assert worker.status() == "running"
        pid1 = worker._proc.pid if worker._proc else None
        assert pid1 is not None
        _assert_valid_wav(tmp_path / r1.audio_url.rsplit("/", 1)[-1])

        r2 = asyncio.run(
            g2p_service.convert_g2p(
                g2p_service.G2PRequest(
                    text="A Elbereth Gilthoniel!",
                    voice="if_sara",
                    language="sindarin",
                    speed=0.9,
                )
            )
        )
        pid2 = worker._proc.pid if worker._proc else None
        assert pid2 == pid1, "Warm worker must reuse the same kokoro-cli serve PID"
        _assert_valid_wav(tmp_path / r2.audio_url.rsplit("/", 1)[-1])
    finally:
        worker.close()
    assert worker.status() == "idle"


def test_kokoro_cli_weighted_voice_blending_live(tmp_path: Path):
    """Verify kokoro-cli v0.3.0 weighted style-vector blending synthesizes cleanly."""
    out_wav = tmp_path / "blend.wav"
    res = subprocess.run(
        [
            str(KOKORO_CLI_PATH),
            "speak",
            "--phonemes",
            "--voice",
            "ef_dora:0.7,bf_emma:0.3",
            "--out",
            str(out_wav),
            "--",
            "ˈa ɛlˈbɛɾɛθ ɡilˈθɔniɛl!",
        ],
        capture_output=True,
        text=True,
        check=False,
        timeout=45,
    )
    assert res.returncode == 0, f"Blended speak failed: {res.stderr}"
    combined_err = res.stderr.lower()
    assert (
        "unmapped" not in combined_err
        and "not present in the model" not in combined_err
    ), f"kokoro-cli skipped phoneme(s) during blended speak: {res.stderr}"
    _assert_valid_wav(out_wav)
