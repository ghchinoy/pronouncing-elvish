import asyncio
import collections
import contextlib
import hashlib
import json
import logging
import os
import queue
import re
import subprocess
import sys
import threading
import time
import uuid
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

# Ensure we can import pronounce and arda packages
PRONOUNCING_ELVISH_PATH = os.environ.get(
    "PRONOUNCING_ELVISH_PATH", os.path.dirname(os.path.abspath(__file__))
)
ARDA_PATH = os.environ.get("ARDA_PATH", "")

if PRONOUNCING_ELVISH_PATH not in sys.path:
    sys.path.insert(0, PRONOUNCING_ELVISH_PATH)
if ARDA_PATH and ARDA_PATH not in sys.path:
    sys.path.insert(0, ARDA_PATH)

try:
    from pronounce import __version__, normalize_language, process_word
except ImportError as e:
    print(f"Error: Could not import dependencies: {e}", file=sys.stderr)
    raise RuntimeError(f"Dependency import failed: {e}") from e

logger = logging.getLogger("elvish_g2p_api")

# Operational bounds and security limits
MAX_TEXT_LENGTH = 2000
MAX_PHONEMES_LENGTH = 2500
SUBPROCESS_TIMEOUT_SECONDS = 45
WARM_STARTUP_TIMEOUT_SECONDS = 30
AUDIO_CACHE_TTL_SECONDS = 900  # 15 minutes
AUDIO_CACHE_MAX_FILES = 200
RATE_LIMIT_REQUESTS = int(os.environ.get("G2P_RATE_LIMIT_REQUESTS", "30"))
RATE_LIMIT_WINDOW_SECONDS = int(os.environ.get("G2P_RATE_LIMIT_WINDOW_SECONDS", "60"))

# Strict allowlist of Kokoro voices (canonical IDs and friendly shorthands)
VOICE_MAP: dict[str, str] = {
    # American voices
    "sarah": "af_sarah",
    "af_sarah": "af_sarah",
    "bella": "af_bella",
    "af_bella": "af_bella",
    "nicole": "af_nicole",
    "af_nicole": "af_nicole",
    "adam": "am_adam",
    "am_adam": "am_adam",
    "michael": "am_michael",
    "am_michael": "am_michael",
    # British voices
    "alice": "bf_alice",
    "bf_alice": "bf_alice",
    "emma": "bf_emma",
    "bf_emma": "bf_emma",
    "isabella": "bf_isabella",
    "bf_isabella": "bf_isabella",
    "lily": "bf_lily",
    "bf_lily": "bf_lily",
    "daniel": "bm_daniel",
    "bm_daniel": "bm_daniel",
    "fable": "bm_fable",
    "bm_fable": "bm_fable",
    "george": "bm_george",
    "bm_george": "bm_george",
    "lewis": "bm_lewis",
    "bm_lewis": "bm_lewis",
    # Spanish voices (pure monophthongs & crisp alveolar taps; top Elvish picks)
    "dora": "ef_dora",
    "ef_dora": "ef_dora",
    "alex": "em_alex",
    "em_alex": "em_alex",
    # Italian voices (pure monophthongs & lyrical verse cadence)
    "sara": "if_sara",
    "if_sara": "if_sara",
    "nicola": "im_nicola",
    "im_nicola": "im_nicola",
    # French voices (useful for Sindarin front-rounded 'y')
    "siwis": "ff_siwis",
    "ff_siwis": "ff_siwis",
}

AUDIO_FILENAME_RE = re.compile(r"^[a-f0-9]{32}\.wav$")
CONTROL_CHAR_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

# Setup temporary audio cache directory
AUDIO_CACHE_DIR = os.environ.get(
    "AUDIO_CACHE_DIR", os.path.join(PRONOUNCING_ELVISH_PATH, "temp_audio")
)
os.makedirs(AUDIO_CACHE_DIR, exist_ok=True)

_rate_limit_lock = threading.Lock()
_rate_limit_buckets: dict[str, collections.deque[float]] = collections.defaultdict(
    collections.deque
)


class WarmWorkerUnsupportedError(RuntimeError):
    """Raised when the configured kokoro-cli binary does not support `serve` mode."""


class KokoroWarmWorker:
    """Persistent `kokoro-cli serve` JSON-lines worker eliminating cold ONNX reloads.

    Protocol (matching kokoro-rs `kokoro-cli serve`, v0.3.0+):
    - Startup emits `RESULT {"kind":"ready","ok":true,"load_ms":...}` on stdout.
    - Each request is one JSON line on stdin:
      `{"id":"...","text":"...","phonemes":true,"voice":"...","speed":1.0,"out":"..."}`
    - Each response is one `RESULT {json}` line on stdout with matching `id`.
    - Automatically falls back cleanly (raising WarmWorkerUnsupportedError) when
      paired with an older `kokoro-cli` binary lacking the `serve` subcommand.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._proc: subprocess.Popen[str] | None = None
        self._cli_path: str | None = None
        self._stdout_queue: queue.Queue[str | None] | None = None
        self._unsupported_cli_paths: set[str] = set()

    def _mode(self) -> str:
        raw = os.environ.get("KOKORO_WARM_WORKER", "auto").strip().lower()
        if raw in ("0", "false", "off", "no", "disabled"):
            return "disabled"
        if raw in ("1", "true", "on", "yes", "required"):
            return "enabled"
        return "auto"

    def status(self) -> str:
        mode = self._mode()
        if mode == "disabled":
            return "disabled"
        with self._lock:
            if self._proc is not None and self._proc.poll() is None:
                return "running"
            if self._unsupported_cli_paths:
                return "fallback"
            return "idle"

    def _kill_locked(self) -> None:
        proc = self._proc
        self._proc = None
        self._stdout_queue = None
        if proc is None:
            return
        with contextlib.suppress(OSError):
            if proc.stdin is not None:
                proc.stdin.close()
        if proc.poll() is None:
            with contextlib.suppress(OSError):
                proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                with contextlib.suppress(OSError):
                    proc.kill()
                with contextlib.suppress(OSError, subprocess.TimeoutExpired):
                    proc.wait(timeout=2)

    def close(self) -> None:
        """Gracefully terminate the warm worker process if running."""
        with self._lock:
            self._kill_locked()

    def reset_support_cache(self) -> None:
        """Clear cached unsupported CLI paths (useful in tests)."""
        with self._lock:
            self._unsupported_cli_paths.clear()

    def _read_result_locked(
        self, expected_kind: str, expected_id: str | None, timeout: float
    ) -> dict[str, Any]:
        assert self._stdout_queue is not None
        deadline = time.monotonic() + timeout
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError(
                    f"kokoro-cli serve timed out after {timeout:.1f}s waiting for {expected_kind}"
                )
            try:
                line = self._stdout_queue.get(timeout=remaining)
            except queue.Empty as e:
                raise TimeoutError(
                    f"kokoro-cli serve timed out after {timeout:.1f}s waiting for {expected_kind}"
                ) from e

            if line is None:
                rc = self._proc.poll() if self._proc is not None else None
                raise EOFError(f"kokoro-cli serve exited unexpectedly (code={rc})")

            stripped = line.strip()
            if not stripped.startswith("RESULT "):
                continue
            try:
                payload = json.loads(stripped[7:])
            except json.JSONDecodeError:
                continue
            if not isinstance(payload, dict):
                continue
            if payload.get("kind") == expected_kind and (
                expected_id is None or payload.get("id") == expected_id
            ):
                return payload

    def _ensure_started_locked(self, cli_path: str) -> None:
        if (
            self._proc is not None
            and self._proc.poll() is None
            and self._cli_path == cli_path
        ):
            return

        if cli_path in self._unsupported_cli_paths:
            raise WarmWorkerUnsupportedError(
                f"{cli_path} does not support 'serve' subcommand"
            )

        self._kill_locked()
        try:
            proc = subprocess.Popen(
                [cli_path, "serve"],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                bufsize=1,
            )
        except OSError as e:
            self._unsupported_cli_paths.add(cli_path)
            raise WarmWorkerUnsupportedError(
                f"Could not launch kokoro-cli serve: {e}"
            ) from e
        out_q: queue.Queue[str | None] = queue.Queue()

        def _stdout_reader(stream: Any, q: queue.Queue[str | None]) -> None:
            try:
                for raw_line in stream:
                    q.put(raw_line)
            finally:
                q.put(None)

        def _stderr_drain(stream: Any) -> None:
            with contextlib.suppress(OSError, ValueError):
                for err_line in stream:
                    err_clean = err_line.strip()
                    if err_clean:
                        logger.warning("kokoro-cli serve stderr: %s", err_clean)

        threading.Thread(
            target=_stdout_reader, args=(proc.stdout, out_q), daemon=True
        ).start()
        threading.Thread(target=_stderr_drain, args=(proc.stderr,), daemon=True).start()

        self._proc = proc
        self._cli_path = cli_path
        self._stdout_queue = out_q

        try:
            ready = self._read_result_locked(
                expected_kind="ready",
                expected_id=None,
                timeout=WARM_STARTUP_TIMEOUT_SECONDS,
            )
            if not ready.get("ok"):
                err = str(ready.get("error", "startup failed"))
                self._kill_locked()
                self._unsupported_cli_paths.add(cli_path)
                raise WarmWorkerUnsupportedError(err)
            logger.info(
                "kokoro-cli serve ready (pid=%s, load_ms=%s)",
                proc.pid,
                ready.get("load_ms"),
            )
        except (EOFError, TimeoutError, OSError) as e:
            self._kill_locked()
            self._unsupported_cli_paths.add(cli_path)
            raise WarmWorkerUnsupportedError(
                f"kokoro-cli serve handshake failed: {e}"
            ) from e

    def synthesize(
        self,
        *,
        cli_path: str,
        phonemes: str,
        voice: str,
        speed: float,
        out_path: str,
        timeout: float = SUBPROCESS_TIMEOUT_SECONDS,
    ) -> dict[str, Any]:
        """Synthesize phonemes via persistent `kokoro-cli serve` worker."""
        if self._mode() == "disabled":
            raise WarmWorkerUnsupportedError("KOKORO_WARM_WORKER is disabled")

        req_id = uuid.uuid4().hex[:12]
        payload = json.dumps(
            {
                "id": req_id,
                "text": phonemes,
                "phonemes": True,
                "voice": voice,
                "speed": round(speed, 2),
                "out": out_path,
            },
            ensure_ascii=False,
        )

        with self._lock:
            self._ensure_started_locked(cli_path)
            assert self._proc is not None and self._proc.stdin is not None
            try:
                self._proc.stdin.write(payload + "\n")
                self._proc.stdin.flush()
                res = self._read_result_locked(
                    expected_kind="synth",
                    expected_id=req_id,
                    timeout=timeout,
                )
            except TimeoutError:
                self._kill_locked()
                raise
            except (EOFError, BrokenPipeError, OSError) as e:
                self._kill_locked()
                raise RuntimeError(f"kokoro-cli serve worker crashed: {e}") from e

            if not res.get("ok"):
                raise RuntimeError(
                    str(res.get("error", "kokoro-cli serve synthesis failed"))
                )
            return res


_warm_worker = KokoroWarmWorker()


@contextlib.asynccontextmanager
async def _lifespan(_app: FastAPI) -> AsyncIterator[None]:
    try:
        yield
    finally:
        _warm_worker.close()


def _client_ip(request: Request) -> str:
    """Extracts the caller IP address without trusting spoofable leftmost headers.

    On Cloud Run (`K_SERVICE` set) or when `G2P_TRUST_PROXY=1`, Google's load
    balancer appends the real client IP to the right of `X-Forwarded-For`, so we
    take the rightmost non-empty hop rather than the caller-controlled leftmost
    value. Elsewhere, fall back to the direct peer address.
    """
    trust_proxy = bool(os.environ.get("K_SERVICE")) or (
        os.environ.get("G2P_TRUST_PROXY") == "1"
    )
    if trust_proxy:
        forwarded = request.headers.get("x-forwarded-for", "")
        if forwarded:
            hops = [hop.strip() for hop in forwarded.split(",") if hop.strip()]
            if hops:
                return hops[-1]
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


def _check_rate_limit(client_key: str, now: float | None = None) -> bool:
    """Returns True if the request is within the sliding-window rate limit."""
    if RATE_LIMIT_REQUESTS <= 0:
        return True
    ts = time.monotonic() if now is None else now
    cutoff = ts - RATE_LIMIT_WINDOW_SECONDS
    with _rate_limit_lock:
        bucket = _rate_limit_buckets[client_key]
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()
        if len(bucket) >= RATE_LIMIT_REQUESTS:
            return False
        bucket.append(ts)
        # Bound total tracked IP keys to avoid unbounded memory growth.
        if len(_rate_limit_buckets) > 4096:
            stale_keys = [
                key
                for key, q in _rate_limit_buckets.items()
                if not q or q[-1] <= cutoff
            ]
            for key in stale_keys:
                del _rate_limit_buckets[key]
        return True


def _resolve_voice(raw_voice: str) -> str:
    """Validates and normalizes a voice name against the strict Kokoro allowlist."""
    normalized = raw_voice.strip().lower()
    voice_id = VOICE_MAP.get(normalized)
    if not voice_id:
        allowed = ", ".join(sorted(set(VOICE_MAP.values())))
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported voice {raw_voice!r}. Allowed voices: {allowed}",
        )
    return voice_id


def _sanitize_phonemes(raw_phonemes: str) -> str:
    """Strips control chars and rejects CLI flag-like phoneme strings."""
    cleaned = CONTROL_CHAR_RE.sub("", raw_phonemes).strip()
    if not cleaned:
        raise HTTPException(
            status_code=400,
            detail="No pronounceable phonemes produced from input text",
        )
    if cleaned.startswith("-"):
        raise HTTPException(
            status_code=400,
            detail="Phoneme string must not start with '-'",
        )
    return cleaned


def _evict_audio_cache(cache_dir: str, now: float | None = None) -> None:
    """Removes expired WAV files and enforces a maximum file count in cache_dir."""
    ts = time.time() if now is None else now
    cutoff = ts - AUDIO_CACHE_TTL_SECONDS
    cache_path = Path(cache_dir)
    if not cache_path.is_dir():
        return

    entries: list[tuple[float, Path]] = []
    for item in cache_path.iterdir():
        if not item.is_file() or not AUDIO_FILENAME_RE.match(item.name):
            continue
        try:
            mtime = item.stat().st_mtime
        except OSError:
            continue
        if mtime < cutoff:
            with contextlib.suppress(OSError):
                item.unlink()
        else:
            entries.append((mtime, item))

    if len(entries) > AUDIO_CACHE_MAX_FILES:
        entries.sort(key=lambda pair: pair[0])
        for _, stale_path in entries[: len(entries) - AUDIO_CACHE_MAX_FILES]:
            with contextlib.suppress(OSError):
                stale_path.unlink()


app = FastAPI(
    title="Elvish G2P & TTS API",
    description="A microservice converting Elvish orthography into IPA and synthesizing speech via local kokoro-cli",
    version=__version__,
    lifespan=_lifespan,
)

# CORS — restrict to the authorised callers.
# Production: www.mithlond.com (Firebase Hosting), lhongant.mithlond.com (primary
# G2P domain), lhon.mithlond.com (alias), candir.mithlond.com (Eldamo A2A/MCP).
# Local dev: localhost on any port (regex covers the variable port uvicorn uses).
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "https://www.mithlond.com",
        "https://lhongant.mithlond.com",
        "https://lhon.mithlond.com",
        "https://candir.mithlond.com",
    ],
    allow_origin_regex=r"http://(localhost|127\.0\.0\.1)(:\d+)?",
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type"],
)


@app.middleware("http")
async def rate_limit_middleware(request: Request, call_next):
    if (
        request.url.path == "/api/g2p"
        and request.method == "POST"
        and not _check_rate_limit(_client_ip(request))
    ):
        return JSONResponse(
            status_code=429,
            content={"detail": "Rate limit exceeded. Please retry shortly."},
        )
    return await call_next(request)


class G2PRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=MAX_TEXT_LENGTH)
    voice: str = Field(default="af_sarah", max_length=32)
    speed: float = Field(default=1.0, allow_inf_nan=False)
    language: str | None = Field(default=None, max_length=16)
    override_phonemes: str | None = Field(default=None, max_length=MAX_PHONEMES_LENGTH)


class G2PResponse(BaseModel):
    status: str
    clean_text: str
    syllables: str
    phonemes: str
    canonical_phonemes: str = ""
    audio_url: str


async def _synthesize_wav(
    *,
    kokoro_cli_path: str,
    phoneme_string: str,
    voice_id: str,
    speed_val: float,
    tmp_filepath: str,
) -> None:
    """Synthesize WAV via warm `kokoro-cli serve` worker, falling back to `speak`."""
    try:
        await asyncio.to_thread(
            _warm_worker.synthesize,
            cli_path=kokoro_cli_path,
            phonemes=phoneme_string,
            voice=voice_id,
            speed=speed_val,
            out_path=tmp_filepath,
            timeout=SUBPROCESS_TIMEOUT_SECONDS,
        )
        return
    except WarmWorkerUnsupportedError:
        pass
    except TimeoutError as e:
        logger.error("kokoro-cli serve timed out after %ds", SUBPROCESS_TIMEOUT_SECONDS)
        if os.path.exists(tmp_filepath):
            os.unlink(tmp_filepath)
        raise HTTPException(
            status_code=504,
            detail="TTS synthesis timed out.",
        ) from e
    except RuntimeError as e:
        logger.error("kokoro-cli serve failed: %s", e)
        if os.path.exists(tmp_filepath):
            os.unlink(tmp_filepath)
        raise HTTPException(
            status_code=500,
            detail="TTS synthesis failed.",
        ) from e

    # One-shot `kokoro-cli speak` fallback (also used when KOKORO_WARM_WORKER=0)
    cmd = [
        kokoro_cli_path,
        "speak",
        "--phonemes",
        "--voice",
        voice_id,
        "--speed",
        f"{speed_val:.2f}",
        "--out",
        tmp_filepath,
        "--",
        phoneme_string,
    ]
    try:
        await asyncio.to_thread(
            subprocess.run,
            cmd,
            capture_output=True,
            text=True,
            check=True,
            timeout=SUBPROCESS_TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired as e:
        logger.error(
            "kokoro-cli synthesis timed out after %ds", SUBPROCESS_TIMEOUT_SECONDS
        )
        if os.path.exists(tmp_filepath):
            os.unlink(tmp_filepath)
        raise HTTPException(
            status_code=504,
            detail="TTS synthesis timed out.",
        ) from e
    except subprocess.CalledProcessError as e:
        logger.error("kokoro-cli failed (exit %d): %s", e.returncode, e.stderr)
        if os.path.exists(tmp_filepath):
            os.unlink(tmp_filepath)
        raise HTTPException(
            status_code=500,
            detail="TTS synthesis failed.",
        ) from e


@app.post("/api/g2p", response_model=G2PResponse)
async def convert_g2p(request: G2PRequest):
    input_text = CONTROL_CHAR_RE.sub("", request.text).strip()
    if not input_text:
        raise HTTPException(status_code=400, detail="Input text cannot be empty")

    voice_id = _resolve_voice(request.voice)
    try:
        language = normalize_language(request.language)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    words = input_text.split()
    translated_words = []
    canonical_words = []
    syllable_displays = []

    for word in words:
        ipa, syll_disp = process_word(
            word, language=language, engine="kokoro", voice=voice_id
        )
        c_ipa, _ = process_word(word, language=language, engine="canonical")
        if ipa:
            translated_words.append(ipa)
        if c_ipa:
            canonical_words.append(c_ipa)
        if syll_disp:
            syllable_displays.append(syll_disp)

    if request.override_phonemes is not None:
        raw_phonemes = request.override_phonemes
    else:
        raw_phonemes = " ".join(translated_words)

    phoneme_string = _sanitize_phonemes(raw_phonemes)
    canonical_string = " ".join(canonical_words)
    syllables_string = "  ".join(syllable_displays)

    # Clamp speed between 0.5 and 2.0 for safety
    speed_val = max(0.5, min(request.speed, 2.0))

    # Content-addressed deterministic WAV filename for instant cache reuse
    os.makedirs(AUDIO_CACHE_DIR, exist_ok=True)
    cache_key = hashlib.sha256(
        f"{voice_id}|{speed_val:.2f}|{phoneme_string}".encode()
    ).hexdigest()[:32]
    audio_filename = f"{cache_key}.wav"
    audio_filepath = os.path.join(AUDIO_CACHE_DIR, audio_filename)

    if os.path.exists(audio_filepath) and os.path.getsize(audio_filepath) > 0:
        with contextlib.suppress(OSError):
            os.utime(audio_filepath, None)
    else:
        kokoro_cli_path = os.environ.get(
            "KOKORO_CLI_PATH",
            os.path.expanduser("~/projects/kokoro-rs/target/release/kokoro-cli"),
        )
        if not os.path.exists(kokoro_cli_path):
            logger.error("Synthesizer engine not found at configured KOKORO_CLI_PATH")
            raise HTTPException(
                status_code=500,
                detail="TTS synthesizer engine is unavailable.",
            )

        # Write atomically via a temporary sibling file to avoid serving partial WAVs
        tmp_filepath = f"{audio_filepath}.{os.getpid()}.{threading.get_ident()}.tmp"
        await _synthesize_wav(
            kokoro_cli_path=kokoro_cli_path,
            phoneme_string=phoneme_string,
            voice_id=voice_id,
            speed_val=speed_val,
            tmp_filepath=tmp_filepath,
        )
        os.replace(tmp_filepath, audio_filepath)

    _evict_audio_cache(AUDIO_CACHE_DIR)

    return G2PResponse(
        status="success",
        clean_text=input_text,
        syllables=syllables_string,
        phonemes=phoneme_string,
        canonical_phonemes=canonical_string,
        audio_url=f"/api/audio/{audio_filename}",
    )


@app.get("/api/audio/{filename}")
async def get_audio(filename: str):
    if not AUDIO_FILENAME_RE.match(filename):
        raise HTTPException(status_code=400, detail="Invalid audio filename")

    cache_root = Path(AUDIO_CACHE_DIR).resolve()
    filepath = (cache_root / filename).resolve()
    if not filepath.is_relative_to(cache_root):
        raise HTTPException(status_code=400, detail="Invalid audio filename")
    if not filepath.is_file():
        raise HTTPException(status_code=404, detail="Audio file not found or expired")
    return FileResponse(str(filepath), media_type="audio/wav")


@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "service": "elvish-g2p-tts-api",
        "warm_worker": _warm_worker.status(),
    }
