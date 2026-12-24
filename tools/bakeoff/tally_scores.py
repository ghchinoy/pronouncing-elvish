#!/usr/bin/env python3
"""
tools/bakeoff/tally_scores.py

Aggregates SME listening bake-off ballots (`schema_version: 1`) from local JSON
files/directories and/or directly from Cloud Firestore (using the Firestore REST
API v1 + `gcloud` access token, with zero extra Python dependencies) into a
ranked Markdown leaderboard and per-phrase breakdown ready for ADR documentation.

Usage:
    # Pull directly from Cloud Firestore (set BAKEOFF_FIRESTORE_PROJECT or --firestore-project)
    BAKEOFF_FIRESTORE_PROJECT=<project> BAKEOFF_FIRESTORE_DATABASE=<db> \\
      .venv/bin/python3 tools/bakeoff/tally_scores.py --firestore

    # Pull from Firestore, archive snapshots locally, and exclude revealed ballots
    .venv/bin/python3 tools/bakeoff/tally_scores.py --firestore \\
      --firestore-project <project> --firestore-database <db> \\
      --save-ballots ./ballots --blind-only

    # Combine Firestore with manually downloaded .json ballots
    .venv/bin/python3 tools/bakeoff/tally_scores.py --firestore ./ballots/*.json

    # Local JSON files only
    .venv/bin/python3 tools/bakeoff/tally_scores.py ./ballots/
"""

from __future__ import annotations

import argparse
import json
import os
import re
import statistics
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict
from pathlib import Path
from typing import Any

DEFAULT_FIRESTORE_PROJECT = os.environ.get("BAKEOFF_FIRESTORE_PROJECT", "")
DEFAULT_FIRESTORE_DATABASE = os.environ.get("BAKEOFF_FIRESTORE_DATABASE", "(default)")
DEFAULT_FIRESTORE_COLLECTION = os.environ.get(
    "BAKEOFF_FIRESTORE_COLLECTION", "tts_bakeoff_submissions"
)


def decode_firestore_value(value: dict[str, Any]) -> Any:
    """Recursively decode a Firestore REST API v1 typed Value object."""
    if "stringValue" in value:
        return str(value["stringValue"])
    if "integerValue" in value:
        return int(value["integerValue"])
    if "doubleValue" in value:
        return float(value["doubleValue"])
    if "booleanValue" in value:
        return bool(value["booleanValue"])
    if "nullValue" in value:
        return None
    if "timestampValue" in value:
        return str(value["timestampValue"])
    if "arrayValue" in value:
        raw_vals = value["arrayValue"].get("values") or []
        return [decode_firestore_value(v) for v in raw_vals]
    if "mapValue" in value:
        raw_fields = value["mapValue"].get("fields") or {}
        return {k: decode_firestore_value(v) for k, v in raw_fields.items()}
    return None


def decode_firestore_document(doc: dict[str, Any]) -> dict[str, Any]:
    """Decode a Firestore REST v1 Document into a plain Python dict."""
    fields = doc.get("fields") or {}
    decoded = {k: decode_firestore_value(v) for k, v in fields.items()}
    doc_name = str(doc.get("name") or "")
    if doc_name and "uid" not in decoded:
        decoded["uid"] = doc_name.rsplit("/", 1)[-1]
    return decoded


def get_gcloud_access_token() -> str:
    """Obtain a GCP OAuth2 bearer token via `gcloud` (user creds, then ADC)."""
    commands = [
        ["gcloud", "auth", "print-access-token"],
        ["gcloud", "auth", "application-default", "print-access-token"],
    ]
    errors: list[str] = []
    for cmd in commands:
        try:
            res = subprocess.run(
                cmd, capture_output=True, text=True, check=False, timeout=15
            )
        except FileNotFoundError as exc:
            raise RuntimeError(
                "gcloud CLI not found in PATH; install Google Cloud SDK or export "
                "ballots as JSON files."
            ) from exc
        token = res.stdout.strip()
        if res.returncode == 0 and token:
            return token
        errors.append(f"{' '.join(cmd)}: {res.stderr.strip()}")
    raise RuntimeError(
        "Failed to obtain GCP access token via gcloud. Run `gcloud auth login` "
        f"or `gcloud auth application-default login`.\nDetails: {'; '.join(errors)}"
    )


def fetch_firestore_ballots(
    project: str = DEFAULT_FIRESTORE_PROJECT,
    database: str = DEFAULT_FIRESTORE_DATABASE,
    collection: str = DEFAULT_FIRESTORE_COLLECTION,
    *,
    token: str | None = None,
) -> list[dict[str, Any]]:
    """Fetch all ballot documents from a Cloud Firestore collection via REST v1."""
    bearer = token or get_gcloud_access_token()
    base_url = (
        "https://firestore.googleapis.com/v1/"
        f"projects/{urllib.parse.quote(project, safe='')}/"
        f"databases/{urllib.parse.quote(database, safe='')}/"
        f"documents/{urllib.parse.quote(collection, safe='')}"
    )

    ballots: list[dict[str, Any]] = []
    page_token: str | None = None
    while True:
        params = {"pageSize": "100"}
        if page_token:
            params["pageToken"] = page_token
        url = f"{base_url}?{urllib.parse.urlencode(params)}"
        req = urllib.request.Request(
            url,
            headers={
                "Authorization": f"Bearer {bearer}",
                "x-goog-user-project": project,
                "Accept": "application/json",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                body = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(
                f"Firestore REST query failed (HTTP {exc.code}) for "
                f"{project}/{database}/{collection}: {detail}"
            ) from exc

        for doc in body.get("documents") or []:
            decoded = decode_firestore_document(doc)
            if isinstance(decoded.get("phrases"), list):
                ballots.append(decoded)

        page_token = body.get("nextPageToken")
        if not page_token:
            break

    return ballots


def save_ballots_to_dir(ballots: list[dict[str, Any]], dest_dir: Path) -> list[Path]:
    """Persist fetched ballots as pretty-printed JSON files in `dest_dir`."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for idx, ballot in enumerate(ballots, 1):
        raw_id = str(ballot.get("uid") or f"ballot-{idx:03d}")
        safe_id = (
            re.sub(r"[^A-Za-z0-9._-]+", "_", raw_id).strip("_") or f"ballot-{idx:03d}"
        )
        out_path = dest_dir / f"{safe_id}.json"
        out_path.write_text(json.dumps(ballot, indent=2) + "\n", encoding="utf-8")
        written.append(out_path)
    return written


def load_ballots(inputs: list[Path]) -> list[dict[str, Any]]:
    """Load all schema_version=1 JSON ballots from file or directory paths."""
    files: list[Path] = []
    for p in inputs:
        if p.is_dir():
            files.extend(sorted(p.glob("*.json")))
        elif p.is_file():
            files.append(p)
        else:
            raise FileNotFoundError(f"Ballot path not found: {p}")

    ballots: list[dict[str, Any]] = []
    for f in files:
        data = json.loads(f.read_text(encoding="utf-8"))
        if isinstance(data, list):
            for item in data:
                if isinstance(item, dict) and "phrases" in item:
                    ballots.append(item)
        elif isinstance(data, dict) and "phrases" in data:
            ballots.append(data)
    return ballots


def summarize_ballots(
    ballots: list[dict[str, Any]],
    *,
    blind_only: bool = False,
) -> dict[str, Any]:
    """Aggregate ratings and winner picks across contenders and phrases."""
    included = [
        b for b in ballots if not (blind_only and bool(b.get("revealed_before_export")))
    ]
    excluded_revealed = len(ballots) - len(included)

    contender_ratings: dict[str, list[float]] = defaultdict(list)
    contender_wins: dict[str, int] = defaultdict(int)
    phrase_wins: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    phrase_ratings: dict[str, dict[str, list[float]]] = defaultdict(
        lambda: defaultdict(list)
    )
    phrase_texts: dict[str, str] = {}
    reviewer_notes: list[tuple[str, str]] = []

    for b in included:
        rev = b.get("reviewer") or {}
        rev_name = str(rev.get("name") or "(anonymous)").strip() or "(anonymous)"
        overall_note = str(rev.get("notes") or "").strip()
        if overall_note:
            reviewer_notes.append((rev_name, overall_note))

        for p in b.get("phrases") or []:
            pid = str(p.get("phrase_id") or "")
            if not pid:
                continue
            phrase_texts[pid] = str(p.get("text") or pid)
            winner = p.get("winner")
            if isinstance(winner, str) and winner:
                contender_wins[winner] += 1
                phrase_wins[pid][winner] += 1
            for cid, val in (p.get("ratings") or {}).items():
                if isinstance(val, (int, float)) and 1 <= val <= 5:
                    contender_ratings[str(cid)].append(float(val))
                    phrase_ratings[pid][str(cid)].append(float(val))

    all_contenders = sorted(set(contender_ratings) | set(contender_wins))
    leaderboard: list[dict[str, Any]] = []
    for cid in all_contenders:
        vals = contender_ratings[cid]
        leaderboard.append(
            {
                "contender_id": cid,
                "wins": contender_wins[cid],
                "ratings_count": len(vals),
                "mean_rating": round(statistics.mean(vals), 2) if vals else 0.0,
                "median_rating": round(statistics.median(vals), 2) if vals else 0.0,
            }
        )
    leaderboard.sort(
        key=lambda r: (r["wins"], r["mean_rating"], r["ratings_count"]),
        reverse=True,
    )

    per_phrase: list[dict[str, Any]] = []
    for pid, text in phrase_texts.items():
        wins_map = dict(
            sorted(phrase_wins[pid].items(), key=lambda kv: kv[1], reverse=True)
        )
        means = {
            cid: round(statistics.mean(vals), 2)
            for cid, vals in phrase_ratings[pid].items()
            if vals
        }
        top_mean = sorted(means.items(), key=lambda kv: kv[1], reverse=True)
        per_phrase.append(
            {
                "phrase_id": pid,
                "text": text,
                "wins": wins_map,
                "mean_ratings": dict(top_mean),
            }
        )

    return {
        "total_ballots": len(ballots),
        "included_ballots": len(included),
        "excluded_revealed": excluded_revealed,
        "leaderboard": leaderboard,
        "per_phrase": per_phrase,
        "reviewer_notes": reviewer_notes,
    }


def render_markdown(summary: dict[str, Any]) -> str:
    """Render aggregated ballot summary as Markdown tables."""
    lines = [
        "# Elvish TTS Bake-Off Tally",
        "",
        f"- **Ballots included:** {summary['included_ballots']} "
        f"(total loaded: {summary['total_ballots']}, "
        f"excluded revealed: {summary['excluded_revealed']})",
        "",
        "## Overall Leaderboard",
        "",
        "| Rank | Contender | Phrase Wins | Mean (1–5) | Median | Ratings (n) |",
        "|---:|---|---:|---:|---:|---:|",
    ]
    for rank, row in enumerate(summary["leaderboard"], 1):
        lines.append(
            f"| {rank} | `{row['contender_id']}` | {row['wins']} | "
            f"{row['mean_rating']:.2f} | {row['median_rating']:.2f} | "
            f"{row['ratings_count']} |"
        )

    lines.extend(
        [
            "",
            "## Per-Phrase Breakdown",
            "",
            "| Phrase | Top Pick(s) | Mean Ratings (1–5) |",
            "|---|---|---|",
        ]
    )
    for p in summary["per_phrase"]:
        wins_str = (
            ", ".join(f"`{k}` ({v})" for k, v in p["wins"].items()) or "(no picks)"
        )
        means_str = (
            ", ".join(f"`{k}`={v:.2f}" for k, v in p["mean_ratings"].items())
            or "(unrated)"
        )
        lines.append(f"| {p['text']} | {wins_str} | {means_str} |")

    if summary["reviewer_notes"]:
        lines.extend(["", "## Reviewer Notes", ""])
        for name, note in summary["reviewer_notes"]:
            lines.append(f"- **{name}:** {note}")

    return "\n".join(lines) + "\n"


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Tally SME bake-off JSON ballots from local files and/or Cloud Firestore."
    )
    parser.add_argument(
        "paths",
        nargs="*",
        type=Path,
        help="Optional ballot JSON files or directories containing *.json ballots.",
    )
    parser.add_argument(
        "--firestore",
        action="store_true",
        help=(
            "Fetch submitted ballots from Cloud Firestore via REST API v1 "
            "(requires --firestore-project or BAKEOFF_FIRESTORE_PROJECT)."
        ),
    )
    parser.add_argument(
        "--firestore-project",
        default=os.environ.get("BAKEOFF_FIRESTORE_PROJECT", ""),
        help="GCP project ID for Firestore (or set BAKEOFF_FIRESTORE_PROJECT).",
    )
    parser.add_argument(
        "--firestore-database",
        default=os.environ.get("BAKEOFF_FIRESTORE_DATABASE", "(default)"),
        help="Firestore database ID (or set BAKEOFF_FIRESTORE_DATABASE; default: (default)).",
    )
    parser.add_argument(
        "--firestore-collection",
        default=os.environ.get(
            "BAKEOFF_FIRESTORE_COLLECTION", "tts_bakeoff_submissions"
        ),
        help=(
            "Firestore collection name (or set BAKEOFF_FIRESTORE_COLLECTION; "
            "default: tts_bakeoff_submissions)."
        ),
    )
    parser.add_argument(
        "--save-ballots",
        type=Path,
        default=None,
        help="Optional directory to archive pulled Firestore ballots as <uid>.json.",
    )
    parser.add_argument(
        "--blind-only",
        action="store_true",
        help="Exclude ballots where revealed_before_export is true.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Emit raw summary JSON instead of Markdown.",
    )
    args = parser.parse_args(argv)
    if not args.firestore and not args.paths:
        parser.error("Provide at least one local ballot path or pass --firestore.")
    if args.firestore and not args.firestore_project:
        parser.error(
            "--firestore requires --firestore-project or BAKEOFF_FIRESTORE_PROJECT."
        )
    return args


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    ballots: list[dict[str, Any]] = []

    if args.firestore:
        fs_ballots = fetch_firestore_ballots(
            project=args.firestore_project,
            database=args.firestore_database,
            collection=args.firestore_collection,
        )
        if args.save_ballots is not None and fs_ballots:
            written = save_ballots_to_dir(fs_ballots, args.save_ballots)
            sys.stderr.write(
                f"Saved {len(written)} Firestore ballot(s) to {args.save_ballots}/\n"
            )
        ballots.extend(fs_ballots)

    if args.paths:
        ballots.extend(load_ballots(args.paths))

    if not ballots:
        sys.stderr.write("No valid bake-off ballots found.\n")
        return 1

    summary = summarize_ballots(ballots, blind_only=args.blind_only)
    if args.as_json:
        print(json.dumps(summary, indent=2))
    else:
        print(render_markdown(summary), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
