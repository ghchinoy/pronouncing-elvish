#!/usr/bin/env python3
"""
generate_bakeoff.py

Generates a reproducible, self-contained blind SME listening bake-off bundle in
`audio_outputs/bakeoff/` comparing `kokoro-rs` voices (US English baseline and
non-US voices already bundled in `kokoro-multi-lang-v1_0`) against Moonshine
Piper voices across the 5 `elvish_workbook.md` phrases plus 2 Sindarin phonology
stress tests (`ð`, `χ`, `yː`).

Outputs (handoff contract for `mithlond-web` `make sync-elvish-bakeoff`):
- `index.html`: Self-contained blind A/B/C listening page (`noindex, nofollow`),
  reviewer metadata form, Copy Markdown, Download `.md` / `.json`, and optional
  `window.MITHLOND_BAKEOFF_SUBMIT(payload)` integration hook.
- `manifest.json`: Machine-readable schema v1 manifest (phrases, contenders,
  shuffled blind order, audio format, metadata).
- `benchmarks.json`: Cold/warm synthesis latency and on-disk footprint summary
  (omitted when `--skip-benchmarks` is set).
- `<phrase_id>__<contender_id>.<wav|mp3>`: 49 synthesized audio clips.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import math
import os
import random
import re
import statistics
import struct
import subprocess
import sys
import time
import wave
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    from pronounce import __version__, process_word
except ImportError as e:
    sys.stderr.write(f"Error: Could not import pronounce module: {e}\n")
    sys.exit(1)

BAKEOFF_ID = "pronouncing-elvish-nrc"
SCHEMA_VERSION = 1

PHRASES: list[dict[str, str]] = [
    {
        "id": "wb1_elen_sila",
        "group": "Workbook (Quenya)",
        "text": "Elen síla lúmenn’ omentielvo",
        "focus": "Long vowels (iː, uː), pure monophthongs, penultimate stress",
    },
    {
        "id": "wb2_namarie",
        "group": "Workbook (Quenya)",
        "text": "Namárië",
        "focus": "Long á (aː), vowel hiatus i.ë, tapped r",
    },
    {
        "id": "wb3_lasto_beth",
        "group": "Workbook (Sindarin)",
        "text": "Lasto beth lammen",
        "focus": "Voiceless dental fricative θ, short pure vowels",
    },
    {
        "id": "wb4_aure_entuluva",
        "group": "Workbook (Quenya)",
        "text": "Aurë entuluva",
        "focus": "Diphthong au (aʊ), pure e/u, multi-syllable rhythm",
    },
    {
        "id": "wb5_elbereth",
        "group": "Workbook (Sindarin)",
        "text": "A Elbereth Gilthoniel",
        "focus": "Hard g (ɡ), θ in medial/final positions, stress",
    },
    {
        "id": "stress1_caradhras",
        "group": "Phonology Stress Test (Sindarin)",
        "text": "Caradhras",
        "focus": "Voiced dental fricative ð + rhotic clusters",
    },
    {
        "id": "stress2_bragollach_nyr",
        "group": "Phonology Stress Test (Sindarin)",
        "text": "Bragollach, Nýr",
        "focus": "Uvular/velar fricative χ + long front rounded vowel yː",
    },
]

CONTENDERS: list[dict[str, str]] = [
    {
        "id": "kokoro_us_bella",
        "bucket": "A: Baseline (kokoro-rs US)",
        "engine": "kokoro-rs",
        "voice": "af_bella",
        "label": "kokoro-rs — af_bella (English US, current baseline)",
        "hosting_delta": "Baseline (0 change)",
    },
    {
        "id": "kokoro_it_sara",
        "bucket": "B: Zero-cost Kokoro control",
        "engine": "kokoro-rs",
        "voice": "if_sara",
        "label": "kokoro-rs — if_sara (Italian, pure monophthongs)",
        "hosting_delta": "Zero hosting change (already in v1.0 bundle)",
    },
    {
        "id": "kokoro_uk_emma",
        "bucket": "B: Zero-cost Kokoro control",
        "engine": "kokoro-rs",
        "voice": "bf_emma",
        "label": "kokoro-rs — bf_emma (English UK RP)",
        "hosting_delta": "Zero hosting change (already in v1.0 bundle)",
    },
    {
        "id": "piper_uk_alba",
        "bucket": "C: Moonshine Piper",
        "engine": "moonshine-piper",
        "lang": "en_gb",
        "voice": "piper_en_GB-alba-medium",
        "label": "Moonshine Piper — en_GB-alba-medium (Scottish, 16.6 MB)",
        "hosting_delta": "Requires libmoonshine; 16.6 MB voice",
    },
    {
        "id": "piper_uk_cori",
        "bucket": "C: Moonshine Piper",
        "engine": "moonshine-piper",
        "lang": "en_gb",
        "voice": "piper_en_GB-cori-high",
        "label": "Moonshine Piper — en_GB-cori-high (British RP High, 29.3 MB)",
        "hosting_delta": "Requires libmoonshine; 29.3 MB voice",
    },
    {
        "id": "piper_it_paola",
        "bucket": "C: Moonshine Piper",
        "engine": "moonshine-piper",
        "lang": "it",
        "voice": "piper_it_IT-paola-medium",
        "label": "Moonshine Piper — it_IT-paola-medium (Italian, 16.6 MB)",
        "hosting_delta": "Requires libmoonshine; 16.6 MB voice",
    },
    {
        "id": "piper_de_thorsten",
        "bucket": "C: Moonshine Piper",
        "engine": "moonshine-piper",
        "lang": "de",
        "voice": "piper_de_DE-thorsten-medium",
        "label": "Moonshine Piper — de_DE-thorsten-medium (German, 16.6 MB)",
        "hosting_delta": "Requires libmoonshine; 16.6 MB voice",
    },
]


def _resolve_paths() -> dict[str, Path]:
    return {
        "kokoro_cli": Path(
            os.environ.get(
                "KOKORO_CLI_PATH",
                os.path.expanduser("~/projects/kokoro-rs/target/release/kokoro-cli"),
            )
        ),
        "moonshine_cli": Path(
            os.environ.get(
                "MOONSHINE_CLI_PATH",
                os.path.expanduser("~/projects/moonshine-go/bin/moonshine"),
            )
        ),
        "moonshine_lib": Path(
            os.environ.get(
                "MOONSHINE_LIB_DIR",
                os.path.expanduser("~/projects/moonshine-go/.moonshine/lib"),
            )
        ),
        "moonshine_tts_cache": Path(
            os.environ.get(
                "MOONSHINE_TTS_CACHE",
                os.path.expanduser(
                    "~/Library/Caches/moonshine_voice/download.moonshine.ai/tts"
                ),
            )
        ),
        "moonshine_tts_data": Path(
            os.environ.get(
                "MOONSHINE_TTS_DATA",
                os.path.expanduser(
                    "~/projects/github/moonshine/core/moonshine-tts/data"
                ),
            )
        ),
    }


def compute_g2p(phrase: str) -> tuple[str, str]:
    """Compute Elvish IPA phonemes and display syllables via `process_word`."""
    phonemes_list: list[str] = []
    syllables_list: list[str] = []
    for word in phrase.split():
        ph, syl = process_word(word)
        if ph:
            phonemes_list.append(ph)
        if syl:
            syllables_list.append(syl)
    return " ".join(phonemes_list), " ".join(syllables_list)


def inspect_wav(path: Path) -> dict[str, float | int]:
    """Read basic WAV header and RMS/peak metrics, tolerating stub headers in tests."""
    size_bytes = path.stat().st_size
    try:
        with wave.open(str(path), "rb") as wf:
            sr = wf.getframerate()
            n = wf.getnframes()
            raw = wf.readframes(n)
    except (wave.Error, EOFError):
        return {
            "sample_rate": 24000,
            "duration_s": 0.0,
            "rms": 0.0,
            "peak_pct": 0.0,
            "bytes": size_bytes,
        }

    if n == 0 or len(raw) < n * 2:
        return {
            "sample_rate": sr,
            "duration_s": round(n / sr, 3) if sr else 0.0,
            "rms": 0.0,
            "peak_pct": 0.0,
            "bytes": size_bytes,
        }

    samples = struct.unpack(f"<{n}h", raw[: n * 2])
    rms = math.sqrt(sum(s * s for s in samples) / n)
    peak = max((abs(s) for s in samples), default=0)
    return {
        "sample_rate": sr,
        "duration_s": round(n / sr, 3),
        "rms": round(rms, 1),
        "peak_pct": round(100.0 * peak / 32767.0, 1),
        "bytes": size_bytes,
    }


def parse_moonshine_stats(text: str) -> dict[str, float]:
    """Extract `load`, `synth`, and `rtf` telemetry printed by `moonshine tts`."""
    m = re.search(r"load=(\d+)ms\s+synth=(\d+)ms\s+rtf=([0-9.]+)x", text)
    if not m:
        return {}
    return {
        "load_ms": float(m.group(1)),
        "synth_ms": float(m.group(2)),
        "rtf": float(m.group(3)),
    }


def transcode_to_mp3(wav_path: Path, mp3_path: Path) -> None:
    """Transcode a WAV clip to 96 kbps mono MP3 via ffmpeg and remove the WAV."""
    cmd = [
        "ffmpeg",
        "-y",
        "-v",
        "error",
        "-i",
        str(wav_path),
        "-codec:a",
        "libmp3lame",
        "-b:a",
        "96k",
        str(mp3_path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=30)
    if res.returncode != 0:
        raise RuntimeError(f"ffmpeg transcode failed for {wav_path}: {res.stderr}")
    wav_path.unlink(missing_ok=True)


def run_cold_synthesis(
    out_dir: Path,
    paths: dict[str, Path],
    audio_format: str,
) -> tuple[list[dict[str, Any]], dict[str, list[dict[str, Any]]]]:
    """Synthesize all phrases x contenders and return deterministically shuffled records."""
    phrase_records: list[dict[str, Any]] = []
    timings: dict[str, list[dict[str, Any]]] = {c["id"]: [] for c in CONTENDERS}

    for p in PHRASES:
        ipa, syllables = compute_g2p(p["text"])
        samples: list[dict[str, Any]] = []

        for c in CONTENDERS:
            base_name = f"{p['id']}__{c['id']}"
            wav_path = out_dir / f"{base_name}.wav"
            final_name = f"{base_name}.{audio_format}"
            final_path = out_dir / final_name

            t0 = time.perf_counter()
            if c["engine"] == "kokoro-rs":
                cmd = [
                    str(paths["kokoro_cli"]),
                    "speak",
                    "--phonemes",
                    "--voice",
                    c["voice"],
                    "--out",
                    str(wav_path),
                    "--",
                    ipa,
                ]
            else:
                cmd = [
                    str(paths["moonshine_cli"]),
                    "--lib-dir",
                    str(paths["moonshine_lib"]),
                    "tts",
                    "--g2p-root",
                    str(paths["moonshine_tts_cache"]),
                    "--language",
                    c["lang"],
                    "--voice",
                    c["voice"],
                    "--ipa",
                    ipa,
                    "-o",
                    str(wav_path),
                ]

            res = subprocess.run(
                cmd, capture_output=True, text=True, check=False, timeout=60
            )
            wall_ms = round((time.perf_counter() - t0) * 1000.0, 1)
            if res.returncode != 0:
                raise RuntimeError(
                    f"Synthesis failed for {c['id']} on {p['id']}: "
                    f"{res.stderr}\n{res.stdout}"
                )

            wav_info = inspect_wav(wav_path)
            if audio_format == "mp3":
                transcode_to_mp3(wav_path, final_path)
                wav_info["bytes"] = final_path.stat().st_size

            m_stats = parse_moonshine_stats(f"{res.stdout}\n{res.stderr}")
            rec: dict[str, Any] = {
                "contender_id": c["id"],
                "bucket": c["bucket"],
                "label": c["label"],
                "hosting_delta": c["hosting_delta"],
                "audio_file": final_name,
                "wall_ms": wall_ms,
                **wav_info,
                **m_stats,
            }
            samples.append(rec)
            if p["id"].startswith("wb"):
                timings[c["id"]].append(rec)

        seed = int(hashlib.sha256(p["id"].encode("utf-8")).hexdigest()[:8], 16)
        rng = random.Random(seed)
        shuffled = list(samples)
        rng.shuffle(shuffled)
        phrase_records.append(
            {
                **p,
                "ipa": ipa,
                "syllables": syllables,
                "samples": shuffled,
            }
        )

    return phrase_records, timings


def run_warm_kokoro_bench(
    phrase_records: list[dict[str, Any]],
    paths: dict[str, Path],
) -> dict[str, Any]:
    """Measure kokoro-cli warm-model latency via `kokoro-cli bench`."""
    wb = [p for p in phrase_records if p["id"].startswith("wb")]
    lines = [
        json.dumps(
            {
                "id": p["id"],
                "text": f"[elvish](/{p['ipa']}/)",
                "voice": "af_bella",
            }
        )
        for p in wb
    ]
    proc = subprocess.run(
        [str(paths["kokoro_cli"]), "bench"],
        input="\n".join(lines) + "\n",
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    )
    load_ms: float | None = None
    synths: list[dict[str, Any]] = []
    for line in proc.stdout.splitlines():
        if line.startswith("RESULT "):
            obj = json.loads(line[len("RESULT ") :])
            if obj.get("kind") == "load":
                load_ms = round(float(obj["load_ms"]), 1)
            elif obj.get("kind") == "synth" and obj.get("ok"):
                synths.append(obj)
    return {
        "load_ms": load_ms,
        "warm_median_ms": round(
            statistics.median(float(s["total_ms"]) for s in synths), 1
        )
        if synths
        else 0.0,
        "warm_mean_ms": round(statistics.mean(float(s["total_ms"]) for s in synths), 1)
        if synths
        else 0.0,
        "runs": synths,
    }


def run_moonshine_kokoro_bench(
    phrase_records: list[dict[str, Any]],
    paths: dict[str, Path],
    tmp_dir: Path,
) -> dict[str, Any]:
    """Measure Moonshine quantized Kokoro `.ort` cold/warm latency."""
    wb = [p for p in phrase_records if p["id"].startswith("wb")]
    runs: list[dict[str, Any]] = []
    for p in wb:
        out_wav = tmp_dir / f".ms_kokoro_{p['id']}.wav"
        t0 = time.perf_counter()
        res = subprocess.run(
            [
                str(paths["moonshine_cli"]),
                "--lib-dir",
                str(paths["moonshine_lib"]),
                "tts",
                "--g2p-root",
                str(paths["moonshine_tts_data"]),
                "--language",
                "en_us",
                "--voice",
                "kokoro_af_bella",
                "--ipa",
                p["ipa"],
                "-o",
                str(out_wav),
            ],
            capture_output=True,
            text=True,
            check=True,
            timeout=60,
        )
        wall_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        stats = parse_moonshine_stats(f"{res.stdout}\n{res.stderr}")
        runs.append({"id": p["id"], "wall_ms": wall_ms, **stats})
        out_wav.unlink(missing_ok=True)
    return {
        "cold_median_ms": round(statistics.median(r["wall_ms"] for r in runs), 1),
        "load_median_ms": round(statistics.median(r["load_ms"] for r in runs), 1)
        if all("load_ms" in r for r in runs)
        else 0.0,
        "warm_synth_median_ms": round(statistics.median(r["synth_ms"] for r in runs), 1)
        if all("synth_ms" in r for r in runs)
        else 0.0,
        "runs": runs,
    }


def measure_footprints(paths: dict[str, Path]) -> dict[str, float]:
    """Measure on-disk binary and model asset footprints in MB."""

    def size_mb(p: Path) -> float:
        if not p.exists():
            return 0.0
        if p.is_file():
            return round(p.stat().st_size / (1024 * 1024), 1)
        total = sum(f.stat().st_size for f in p.rglob("*") if f.is_file())
        return round(total / (1024 * 1024), 1)

    kokoro_model_dir = Path(
        os.environ.get(
            "KOKORO_MODEL_DIR",
            os.path.expanduser("~/.local/share/kokoro/models/v1.0"),
        )
    )
    piper_dir = paths["moonshine_tts_cache"] / "en_gb" / "piper-voices"
    alba_files = (
        list(piper_dir.glob("en_GB-alba-medium.*")) if piper_dir.is_dir() else []
    )
    cori_files = list(piper_dir.glob("en_GB-cori-high.*")) if piper_dir.is_dir() else []
    ms_libs = (
        list(paths["moonshine_lib"].glob("libmoonshine.*"))
        if paths["moonshine_lib"].is_dir()
        else []
    )

    return {
        "kokoro_cli_bin_mb": size_mb(paths["kokoro_cli"]),
        "kokoro_v1_model_onnx_mb": size_mb(kokoro_model_dir / "model.onnx"),
        "kokoro_v1_voices_bin_mb": size_mb(kokoro_model_dir / "voices.bin"),
        "kokoro_v1_full_dir_mb": size_mb(kokoro_model_dir),
        "libmoonshine_mb": round(
            sum(f.stat().st_size for f in ms_libs) / (1024 * 1024), 1
        ),
        "moonshine_kokoro_ort_dir_mb": size_mb(paths["moonshine_tts_data"] / "kokoro"),
        "moonshine_piper_alba_mb": round(
            sum(f.stat().st_size for f in alba_files) / (1024 * 1024), 1
        ),
        "moonshine_piper_cori_mb": round(
            sum(f.stat().st_size for f in cori_files) / (1024 * 1024), 1
        ),
    }


def render_html(
    phrase_records: list[dict[str, Any]],
    summary: dict[str, Any] | None,
    generated_at: str,
    audio_format: str,
) -> str:
    """Render the self-contained blind SME listening page (`index.html`)."""
    cards_html: list[str] = []
    total_phrases = len(phrase_records)

    for idx, p in enumerate(phrase_records, 1):
        pid = html.escape(p["id"], quote=True)
        sample_rows: list[str] = []
        for s_idx, s in enumerate(p["samples"], 1):
            label_esc = html.escape(str(s["label"]))
            bucket_esc = html.escape(str(s["bucket"]))
            delta_esc = html.escape(str(s["hosting_delta"]))
            cid = html.escape(str(s["contender_id"]), quote=True)
            audio_src = html.escape(str(s["audio_file"]), quote=True)
            rate_buttons = "".join(
                f'<button type="button" class="rate-btn" data-val="{v}" '
                f'aria-label="Rate Sample {s_idx} {v} out of 5">{v}</button>'
                for v in range(1, 6)
            )
            sample_rows.append(
                f"""
                <div class="sample" data-phrase="{pid}" data-contender="{cid}" data-sample-num="{s_idx}">
                  <div class="sample-head">
                    <span class="blind-label">Sample {s_idx}</span>
                    <span class="reveal-info hidden">
                      <strong>{label_esc}</strong>
                      <span class="pill">{bucket_esc}</span>
                      <span class="meta">{delta_esc}</span>
                    </span>
                    <span class="stats">{s["duration_s"]}s</span>
                  </div>
                  <audio controls preload="none" src="{audio_src}"></audio>
                  <div class="score-bar">
                    <span class="score-label">Pronunciation (1–5):</span>
                    <div class="rate-group" role="group" aria-label="Rating for Sample {s_idx}">
                      {rate_buttons}
                    </div>
                    <label class="winner-pick">
                      <input type="radio" name="win_{pid}" value="{cid}"> Best for this phrase
                    </label>
                  </div>
                </div>
                """
            )

        cards_html.append(
            f"""
            <section class="phrase-card" data-phrase="{pid}" data-phrase-text="{html.escape(p["text"], quote=True)}" data-phrase-ipa="{html.escape(p["ipa"], quote=True)}">
              <div class="phrase-header">
                <span class="group-tag">{html.escape(p["group"])}</span>
                <h2>{idx}. {html.escape(p["text"])}</h2>
                <p class="focus">{html.escape(p["focus"])}</p>
                <div class="g2p-box">
                  <div><strong>Syllables:</strong> <code>{html.escape(p["syllables"])}</code></div>
                  <div><strong>IPA:</strong> <code>{html.escape(p["ipa"])}</code></div>
                </div>
              </div>
              <div class="samples">
                {"".join(sample_rows)}
              </div>
              <div class="phrase-note">
                <label for="note_{pid}">Phrase notes (optional — e.g. specific vowel, r, θ/ð, or stress comments):</label>
                <input type="text" id="note_{pid}" class="phrase-note-input" placeholder="e.g. Sample 2 nailed θ; Sample 5 sounded too American on long vowels">
              </div>
            </section>
            """
        )

    bench_section = ""
    if summary is not None:
        bench_rows: list[str] = []
        for stats in summary.get("cold_by_contender", {}).values():
            load_cell = (
                f"{stats['load_median_ms']} ms" if "load_median_ms" in stats else "—"
            )
            warm_cell = (
                f"<strong>{stats['warm_synth_median_ms']} ms</strong>"
                if "warm_synth_median_ms" in stats
                else "—"
            )
            bench_rows.append(
                f"<tr><td>{html.escape(str(stats['label']))}</td>"
                f"<td>{stats['cold_median_ms']} ms</td>"
                f"<td>{load_cell}</td>"
                f"<td>{warm_cell}</td></tr>"
            )
        wb = summary.get("kokoro_warm_bench")
        if wb:
            bench_rows.append(
                f"<tr><td>kokoro-rs warm (<code>kokoro-cli bench</code>, af_bella)</td>"
                f"<td>—</td><td>{wb['load_ms']} ms (once)</td>"
                f"<td><strong>{wb['warm_median_ms']} ms</strong></td></tr>"
            )
        mk = summary.get("moonshine_kokoro")
        if mk:
            bench_rows.append(
                f"<tr><td>Moonshine Kokoro quantized .ort (kokoro_af_bella, 105 MB)</td>"
                f"<td>{mk['cold_median_ms']} ms</td><td>{mk['load_median_ms']} ms</td>"
                f"<td><strong>{mk['warm_synth_median_ms']} ms</strong></td></tr>"
            )
        bench_section = f"""
        <section class="phrase-card reveal-info hidden" id="benchSection">
          <h2>Measured Latency Summary (5 Workbook Phrases, CPU)</h2>
          <p class="focus">Hidden during blind review to avoid biasing listening ratings.</p>
          <div class="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Engine / Voice</th>
                  <th>Cold Subprocess (median)</th>
                  <th>Model Load</th>
                  <th>Warm Synthesis (median)</th>
                </tr>
              </thead>
              <tbody>{"".join(bench_rows)}</tbody>
            </table>
          </div>
        </section>
        """

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <meta name="robots" content="noindex, nofollow">
  <link rel="icon" type="image/svg+xml" href="/favicon.svg">
  <link rel="icon" href="/favicon.ico">
  <link rel="apple-touch-icon" href="/apple-touch-icon.png">
  <title>Elvish TTS Blind Listening Bake-Off — Mithlond</title>
  <style>
    :root {{
      --bg: #faf8f4;
      --card: #ffffff;
      --ink: #1e242b;
      --muted: #5c6672;
      --accent: #2c5e4f;
      --accent-soft: #e6f0ec;
      --border: #e3ded4;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background: var(--bg);
      color: var(--ink);
      max-width: 1020px;
      margin: 0 auto;
      padding: 28px 20px 72px;
      line-height: 1.5;
    }}
    header {{
      border-bottom: 2px solid var(--border);
      padding-bottom: 18px;
      margin-bottom: 24px;
    }}
    .eyebrow {{
      font-size: 0.78rem;
      text-transform: uppercase;
      letter-spacing: 0.08em;
      color: var(--accent);
      font-weight: 700;
    }}
    h1 {{ margin: 4px 0 8px; font-size: 1.75rem; }}
    .meta-strip {{
      color: var(--muted);
      font-size: 0.85rem;
      display: flex;
      gap: 16px;
      flex-wrap: wrap;
      margin-top: 6px;
    }}
    .reviewer-card, .phrase-card {{
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 20px;
      margin-bottom: 22px;
      box-shadow: 0 1px 3px rgba(0, 0, 0, 0.04);
    }}
    .reviewer-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
      gap: 14px;
      margin-top: 10px;
    }}
    .field label {{
      display: block;
      font-size: 0.84rem;
      font-weight: 600;
      margin-bottom: 4px;
      color: var(--muted);
    }}
    input[type="text"], textarea {{
      width: 100%;
      padding: 8px 10px;
      border: 1px solid var(--border);
      border-radius: 8px;
      font: inherit;
      font-size: 0.92rem;
      background: #fff;
      color: var(--ink);
    }}
    .toolbar {{
      display: flex;
      gap: 10px;
      flex-wrap: wrap;
      align-items: center;
      margin-top: 16px;
    }}
    button.primary, button.secondary {{
      padding: 9px 15px;
      border-radius: 8px;
      border: 1px solid var(--accent);
      cursor: pointer;
      font-weight: 600;
      font-size: 0.9rem;
    }}
    button.primary {{ background: var(--accent); color: #fff; }}
    button.secondary {{ background: #fff; color: var(--accent); }}
    button:focus-visible, input:focus-visible, textarea:focus-visible {{
      outline: 2px solid var(--accent);
      outline-offset: 2px;
    }}
    .progress-badge {{
      margin-left: auto;
      font-size: 0.85rem;
      font-weight: 600;
      color: var(--accent);
      background: var(--accent-soft);
      padding: 5px 12px;
      border-radius: 999px;
    }}
    .group-tag {{
      font-size: 0.76rem;
      text-transform: uppercase;
      letter-spacing: 0.06em;
      color: var(--accent);
      font-weight: 700;
    }}
    .phrase-header h2 {{ margin: 4px 0; font-size: 1.3rem; }}
    .focus {{ margin: 0 0 10px; color: var(--muted); font-size: 0.92rem; }}
    .g2p-box {{
      background: #f3f0e8;
      padding: 10px 14px;
      border-radius: 8px;
      font-size: 0.92rem;
      display: flex;
      gap: 24px;
      flex-wrap: wrap;
    }}
    code {{ font-family: ui-monospace, SFMono-Regular, Menlo, monospace; }}
    .sample {{ border-top: 1px solid var(--border); padding: 12px 0; }}
    .sample:first-child {{ border-top: none; }}
    .sample-head {{
      display: flex;
      align-items: center;
      gap: 10px;
      flex-wrap: wrap;
      margin-bottom: 6px;
    }}
    .blind-label {{ font-weight: 700; min-width: 78px; }}
    .pill {{
      background: var(--accent-soft);
      color: var(--accent);
      font-size: 0.75rem;
      padding: 2px 8px;
      border-radius: 999px;
      margin-left: 6px;
    }}
    .meta, .stats {{ color: var(--muted); font-size: 0.82rem; }}
    .stats {{ margin-left: auto; }}
    audio {{ width: 100%; height: 36px; }}
    .score-bar {{
      display: flex;
      align-items: center;
      gap: 8px;
      flex-wrap: wrap;
      margin-top: 6px;
      font-size: 0.85rem;
    }}
    .score-label {{ color: var(--muted); }}
    .rate-group {{ display: inline-flex; gap: 4px; }}
    .rate-btn {{
      width: 30px;
      height: 28px;
      border: 1px solid var(--border);
      background: #fff;
      border-radius: 6px;
      cursor: pointer;
      font-weight: 600;
    }}
    .rate-btn.active {{
      background: var(--accent);
      color: #fff;
      border-color: var(--accent);
    }}
    .winner-pick {{ margin-left: 10px; cursor: pointer; font-weight: 500; }}
    .phrase-note {{
      border-top: 1px dashed var(--border);
      margin-top: 10px;
      padding-top: 10px;
    }}
    .phrase-note label {{
      display: block;
      font-size: 0.82rem;
      color: var(--muted);
      margin-bottom: 4px;
    }}
    .hidden {{ display: none !important; }}
    .status-msg {{
      font-size: 0.88rem;
      color: var(--accent);
      font-weight: 600;
      margin-top: 10px;
      min-height: 1.3em;
    }}
    .table-wrap {{ overflow-x: auto; }}
    table {{
      width: 100%;
      border-collapse: collapse;
      margin-top: 10px;
      background: var(--card);
      border: 1px solid var(--border);
    }}
    th, td {{
      text-align: left;
      padding: 9px 12px;
      border-bottom: 1px solid var(--border);
      font-size: 0.88rem;
    }}
    th {{ background: #f3f0e8; }}
    #exportOut {{
      min-height: 150px;
      margin-top: 12px;
      font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
      font-size: 0.82rem;
    }}
  </style>
</head>
<body>
  <header>
    <div class="eyebrow">Unlisted SME Listening Study · {BAKEOFF_ID}</div>
    <h1>Elvish TTS Engine &amp; Voice Bake-Off</h1>
    <p>
      Listen to each phrase blind and rate pronunciation fidelity against Tolkien's Appendix E
      phonology (pure monophthongs, vowel length <code>ː</code>, dental fricatives <code>θ/ð</code>,
      <code>χ</code>, front rounded <code>y</code>, tapped <code>r</code>, and penultimate/antepenultimate stress).
      Every sample for a phrase was generated from the exact same <code>arda.pron</code> + <code>pronounce.py</code> IPA string.
      Sample order is shuffled independently per phrase.
    </p>
    <div class="meta-strip">
      <span>G2P Engine: <code>v{html.escape(__version__)}</code></span>
      <span>Format: <code>{html.escape(audio_format.upper())}</code></span>
      <span>Generated: <code>{html.escape(generated_at)}</code></span>
    </div>
  </header>

  <section class="reviewer-card">
    <h2>Reviewer Details</h2>
    <div class="reviewer-grid">
      <div class="field">
        <label for="reviewerName">Your Name or Handle</label>
        <input type="text" id="reviewerName" placeholder="e.g. G. H. Chinoy">
      </div>
      <div class="field">
        <label for="reviewerRole">Perspective / Role (optional)</label>
        <input type="text" id="reviewerRole" placeholder="e.g. Tolkien linguistics SME, Developer">
      </div>
    </div>
    <div class="field" style="margin-top: 12px;">
      <label for="reviewerNotes">Overall Listening Notes (optional)</label>
      <textarea id="reviewerNotes" rows="2" placeholder="Overall impressions on vowel purity, prosody, or voice preference..."></textarea>
    </div>
    <div class="toolbar">
      <button type="button" class="primary hidden" id="submitHookBtn">Submit Scores</button>
      <button type="button" class="primary" id="copyMdBtn">Copy Markdown</button>
      <button type="button" class="secondary" id="downloadMdBtn">Download .md</button>
      <button type="button" class="secondary" id="downloadJsonBtn">Download .json</button>
      <button type="button" class="secondary" id="toggleReveal">Reveal Engines &amp; Voices</button>
      <span class="progress-badge" id="progressBadge">0 / {total_phrases} phrases picked</span>
    </div>
    <div class="status-msg" id="statusMsg" role="status" aria-live="polite"></div>
    <textarea id="exportOut" class="hidden" readonly aria-label="Exported Markdown summary"></textarea>
  </section>

  {"".join(cards_html)}

  {bench_section}

  <script>
    (() => {{
      const BAKEOFF_ID = {json.dumps(BAKEOFF_ID)};
      const SCHEMA_VERSION = {SCHEMA_VERSION};
      const ENGINE_VERSION = {json.dumps(__version__)};
      const TOTAL_PHRASES = {total_phrases};

      let revealed = false;
      let everRevealed = false;

      const revealBtn = document.getElementById('toggleReveal');
      const statusMsg = document.getElementById('statusMsg');
      const exportOut = document.getElementById('exportOut');
      const progressBadge = document.getElementById('progressBadge');
      const submitHookBtn = document.getElementById('submitHookBtn');

      function setStatus(msg) {{
        statusMsg.textContent = msg;
      }}

      function updateProgress() {{
        const picked = document.querySelectorAll('.phrase-card[data-phrase] input[type="radio"]:checked').length;
        progressBadge.textContent = `${{picked}} / ${{TOTAL_PHRASES}} phrases picked`;
      }}

      revealBtn.addEventListener('click', () => {{
        revealed = !revealed;
        if (revealed) everRevealed = true;
        document.querySelectorAll('.reveal-info').forEach(el => el.classList.toggle('hidden', !revealed));
        revealBtn.textContent = revealed ? 'Hide Engines & Voices (Blind Mode)' : 'Reveal Engines & Voices';
      }});

      document.querySelectorAll('.rate-btn').forEach(btn => {{
        btn.addEventListener('click', () => {{
          const group = btn.parentElement;
          group.querySelectorAll('.rate-btn').forEach(b => b.classList.remove('active'));
          btn.classList.add('active');
          btn.closest('.sample').dataset.rating = btn.dataset.val;
        }});
      }});

      document.querySelectorAll('.phrase-card[data-phrase] input[type="radio"]').forEach(radio => {{
        radio.addEventListener('change', updateProgress);
      }});

      function buildPayload() {{
        const reviewer = {{
          name: document.getElementById('reviewerName').value.trim(),
          role: document.getElementById('reviewerRole').value.trim(),
          notes: document.getElementById('reviewerNotes').value.trim(),
        }};
        const phrases = [];
        document.querySelectorAll('.phrase-card[data-phrase]').forEach(card => {{
          const pid = card.dataset.phrase;
          const winEl = card.querySelector(`input[name="win_${{pid}}"]:checked`);
          const noteEl = document.getElementById(`note_${{pid}}`);
          const ratings = {{}};
          card.querySelectorAll('.sample').forEach(s => {{
            if (s.dataset.rating) {{
              ratings[s.dataset.contender] = Number(s.dataset.rating);
            }}
          }});
          phrases.push({{
            phrase_id: pid,
            text: card.dataset.phraseText,
            ipa: card.dataset.phraseIpa,
            winner: winEl ? winEl.value : null,
            notes: noteEl ? noteEl.value.trim() : '',
            ratings,
          }});
        }});
        return {{
          schema_version: SCHEMA_VERSION,
          bakeoff_id: BAKEOFF_ID,
          engine_version: ENGINE_VERSION,
          submitted_at: new Date().toISOString(),
          revealed_before_export: everRevealed,
          reviewer,
          phrases,
        }};
      }}

      function payloadToMarkdown(payload) {{
        const lines = [
          `# Elvish TTS Bake-Off SME Scores (${{payload.bakeoff_id}})`,
          '',
          `- **Reviewer:** ${{payload.reviewer.name || '(anonymous)'}}${{payload.reviewer.role ? ` (${{payload.reviewer.role}})` : ''}}`,
          `- **Submitted:** ${{payload.submitted_at}}`,
          `- **Revealed before export:** ${{payload.revealed_before_export ? 'yes' : 'no (blind)'}}`,
        ];
        if (payload.reviewer.notes) {{
          lines.push(`- **Overall notes:** ${{payload.reviewer.notes}}`);
        }}
        lines.push('', '| Phrase | Winner | Scores (1–5) | Notes |', '|---|---|---|---|');
        for (const p of payload.phrases) {{
          const scores = Object.entries(p.ratings)
            .map(([k, v]) => `${{k}}=${{v}}`)
            .join(', ') || '(unrated)';
          const safeNotes = (p.notes || '').replace(/\\|/g, '/');
          lines.push(`| ${{p.text}} | ${{p.winner || '(unpicked)'}} | ${{scores}} | ${{safeNotes}} |`);
        }}
        return lines.join('\\n') + '\\n';
      }}

      function slugName(name) {{
        const s = (name || 'anonymous').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
        return s || 'anonymous';
      }}

      function triggerDownload(filename, content, mime) {{
        const blob = new Blob([content], {{ type: mime }});
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = filename;
        document.body.appendChild(a);
        a.click();
        a.remove();
        URL.revokeObjectURL(url);
      }}

      document.getElementById('copyMdBtn').addEventListener('click', async () => {{
        const md = payloadToMarkdown(buildPayload());
        exportOut.value = md;
        exportOut.classList.remove('hidden');
        exportOut.select();
        try {{
          if (navigator.clipboard) {{
            await navigator.clipboard.writeText(md);
            setStatus('Copied Markdown summary to clipboard.');
          }} else {{
            setStatus('Markdown ready below — select and copy.');
          }}
        }} catch (_err) {{
          setStatus('Markdown ready below — select and copy.');
        }}
      }});

      document.getElementById('downloadMdBtn').addEventListener('click', () => {{
        const payload = buildPayload();
        const md = payloadToMarkdown(payload);
        const day = payload.submitted_at.slice(0, 10);
        triggerDownload(`elvish-bakeoff-${{slugName(payload.reviewer.name)}}-${{day}}.md`, md, 'text/markdown;charset=utf-8');
        setStatus('Downloaded Markdown score sheet.');
      }});

      document.getElementById('downloadJsonBtn').addEventListener('click', () => {{
        const payload = buildPayload();
        const day = payload.submitted_at.slice(0, 10);
        triggerDownload(
          `elvish-bakeoff-${{slugName(payload.reviewer.name)}}-${{day}}.json`,
          JSON.stringify(payload, null, 2) + '\\n',
          'application/json;charset=utf-8',
        );
        setStatus('Downloaded JSON score sheet.');
      }});

      // Optional integration hook for mithlond-web (e.g., Firestore / Cloud Run submission)
      if (typeof window.MITHLOND_BAKEOFF_SUBMIT === 'function') {{
        submitHookBtn.classList.remove('hidden');
        submitHookBtn.addEventListener('click', async () => {{
          const payload = buildPayload();
          submitHookBtn.disabled = true;
          setStatus('Submitting scores...');
          try {{
            await window.MITHLOND_BAKEOFF_SUBMIT(payload);
            setStatus('Scores submitted. Thank you!');
          }} catch (err) {{
            setStatus(`Submission failed: ${{err && err.message ? err.message : String(err)}} — use Download .json as fallback.`);
          }} finally {{
            submitHookBtn.disabled = false;
          }}
        }});
      }}
    }})();
  </script>
</body>
</html>
"""


def main(
    output_dir: str = "audio_outputs/bakeoff",
    audio_format: str = "wav",
    skip_benchmarks: bool = False,
) -> Path:
    """Generate the blind SME bake-off static bundle in `output_dir`."""
    if audio_format not in {"wav", "mp3"}:
        raise ValueError(f"Unsupported audio_format: {audio_format!r}")

    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = _resolve_paths()

    if not paths["kokoro_cli"].exists():
        raise FileNotFoundError(
            f"Compiled kokoro-cli not found at {paths['kokoro_cli']}"
        )
    if not paths["moonshine_cli"].exists():
        raise FileNotFoundError(
            f"Compiled moonshine CLI not found at {paths['moonshine_cli']}"
        )

    # Remove stale audio clips from prior format runs
    stale_ext = "mp3" if audio_format == "wav" else "wav"
    for old_clip in out_dir.glob(f"*__*.{stale_ext}"):
        old_clip.unlink(missing_ok=True)

    generated_at = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    print(f"Synthesizing {len(PHRASES) * len(CONTENDERS)} clips ({audio_format})...")
    phrase_records, timings = run_cold_synthesis(out_dir, paths, audio_format)

    summary: dict[str, Any] | None = None
    if not skip_benchmarks:
        print("Running warm kokoro-cli bench and Moonshine Kokoro benchmark...")
        kokoro_warm = run_warm_kokoro_bench(phrase_records, paths)
        moonshine_kokoro = run_moonshine_kokoro_bench(phrase_records, paths, out_dir)
        footprints = measure_footprints(paths)

        cold_by_contender: dict[str, dict[str, Any]] = {}
        for c in CONTENDERS:
            recs = timings[c["id"]]
            entry: dict[str, Any] = {
                "label": c["label"],
                "bucket": c["bucket"],
                "cold_median_ms": round(
                    statistics.median(r["wall_ms"] for r in recs), 1
                ),
                "cold_mean_ms": round(statistics.mean(r["wall_ms"] for r in recs), 1),
            }
            if recs and "load_ms" in recs[0]:
                entry["load_median_ms"] = round(
                    statistics.median(r["load_ms"] for r in recs), 1
                )
                entry["warm_synth_median_ms"] = round(
                    statistics.median(r["synth_ms"] for r in recs), 1
                )
            cold_by_contender[c["id"]] = entry

        summary = {
            "generated_at": generated_at,
            "engine_version": __version__,
            "cold_by_contender": cold_by_contender,
            "kokoro_warm_bench": kokoro_warm,
            "moonshine_kokoro": moonshine_kokoro,
            "footprints_mb": footprints,
        }
        (out_dir / "benchmarks.json").write_text(
            json.dumps(summary, indent=2) + "\n", encoding="utf-8"
        )

    manifest = {
        "schema_version": SCHEMA_VERSION,
        "bakeoff_id": BAKEOFF_ID,
        "engine_version": __version__,
        "generated_at": generated_at,
        "audio_format": audio_format,
        "contenders": CONTENDERS,
        "phrases": [
            {
                "id": p["id"],
                "group": p["group"],
                "text": p["text"],
                "focus": p["focus"],
                "syllables": p["syllables"],
                "ipa": p["ipa"],
                "blind_order": [
                    {
                        "sample_num": i,
                        "contender_id": s["contender_id"],
                        "audio_file": s["audio_file"],
                        "duration_s": s["duration_s"],
                        "bytes": s["bytes"],
                    }
                    for i, s in enumerate(p["samples"], 1)
                ],
            }
            for p in phrase_records
        ],
    }
    (out_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )

    index_path = out_dir / "index.html"
    index_path.write_text(
        render_html(phrase_records, summary, generated_at, audio_format),
        encoding="utf-8",
    )
    # Remove legacy report.html if present so only index.html is served
    legacy_report = out_dir / "report.html"
    if legacy_report.exists():
        legacy_report.unlink()

    print(f"Bundle written to: {out_dir}/ (entry: {index_path})")
    return index_path


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate blind SME Elvish TTS bake-off static bundle."
    )
    parser.add_argument(
        "--output-dir",
        default="audio_outputs/bakeoff",
        help="Destination directory for index.html, manifest.json, and audio clips.",
    )
    parser.add_argument(
        "--format",
        choices=("wav", "mp3"),
        default="wav",
        help="Output audio format (mp3 requires ffmpeg; reduces bundle from ~3.6 MB to ~600 KB).",
    )
    parser.add_argument(
        "--skip-benchmarks",
        action="store_true",
        help="Skip warm kokoro-cli bench and Moonshine quantized Kokoro benchmarks.",
    )
    return parser.parse_args(argv)


if __name__ == "__main__":
    args = _parse_args()
    main(
        output_dir=args.output_dir,
        audio_format=args.format,
        skip_benchmarks=args.skip_benchmarks,
    )
