#!/usr/bin/env python3
"""
tools/bakeoff/tally_scores.py

Aggregates exported SME listening bake-off ballots (`schema_version: 1` JSON
files downloaded from `index.html` or exported from Firestore) into a ranked
Markdown leaderboard and per-phrase breakdown ready for ADR documentation.

Usage:
    .venv/bin/python3 tools/bakeoff/tally_scores.py ballots/*.json
    .venv/bin/python3 tools/bakeoff/tally_scores.py ./ballots_dir/
    .venv/bin/python3 tools/bakeoff/tally_scores.py ./ballots_dir/ --blind-only
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any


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
        description="Tally exported SME bake-off JSON ballots into a Markdown summary."
    )
    parser.add_argument(
        "paths",
        nargs="+",
        type=Path,
        help="Ballot JSON files or directories containing *.json ballots.",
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
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    ballots = load_ballots(args.paths)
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
