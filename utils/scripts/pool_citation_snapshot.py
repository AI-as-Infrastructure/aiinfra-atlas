"""
Snapshot and compare the citation lists a study pool serves, so a reseed can be
shown not to have changed what reviewers see beyond the answers themselves
(add-in-text-citations, tasks 3.0 and 4.3a).

A reseed regenerates every answer but should not change retrieval: the same
prompts against the same vector store should return the same passages. That
matters for the #79 known-defect control, which lives in the retrieved passages'
metadata, not in the answers. This confirms it instead of assuming it.

  snapshot --out FILE        Record the current pool: per prompt, a hash of each
                             citation's text and its date, in list order. Run it
                             BEFORE deleting the old project.
  compare --baseline FILE    Compare the current pool against a snapshot.

Prompts are matched by question text, since qa_ids change on every seed.
`--year YYYY` additionally counts citations whose date carries any other year,
which is how the #79 defect shows (1895 and 1501 in a 1901 corpus).

The snapshot holds question text, hashes and dates only — no answer or passage
text. Reads Phoenix; writes only the snapshot file. `compare` exits non-zero if
any prompt is missing or any citation list differs.

Usage:
    ENV_FILE=config/.env.production make citation-snapshot OUT=~/pool_v0.4.0_citations.json
    ENV_FILE=config/.env.production make citation-compare BASELINE=~/pool_v0.4.0_citations.json
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path


def _question_key(question: str) -> str:
    return " ".join(str(question or "").split())


def citation_entry(citation: dict) -> dict:
    text = str(citation.get("text") or "")
    date = str((citation.get("metadata") or {}).get("date") or "")
    return {"sha": hashlib.sha256(text.encode("utf-8")).hexdigest()[:16], "date": date}


def off_year(entries: list[dict], year: str) -> list[dict]:
    """Entries whose date names a year, but not this one."""
    out = []
    for e in entries:
        years = re.findall(r"\b(\d{4})\b", e["date"])
        if years and year not in years:
            out.append(e)
    return out


def compare(baseline: dict, current: dict) -> dict:
    """Classify each baseline prompt against the current pool."""
    result = {"identical": [], "reordered": [], "changed": [], "missing": [],
              "added": sorted(set(current) - set(baseline))}
    for question, old in baseline.items():
        new = current.get(question)
        if new is None:
            result["missing"].append(question)
        elif [e["sha"] for e in old] == [e["sha"] for e in new]:
            result["identical"].append(question)
        elif sorted(e["sha"] for e in old) == sorted(e["sha"] for e in new):
            result["reordered"].append(question)
        else:
            result["changed"].append(question)
    return result


def _short(text: str, width: int = 88) -> str:
    return text if len(text) <= width else text[: width - 3] + "..."


async def read_pool() -> tuple[str, dict]:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from backend.services.inter_rater_pool import inter_rater_pool
    from backend.services.inter_rater_service import inter_rater_service

    if inter_rater_pool.load() is None:
        raise SystemExit("No study pool manifest — nothing to snapshot.")
    sessions, _, _ = await inter_rater_service._get_pool(
        include_citations=True, publish_shared=False
    )
    pool = {}
    for s in sessions:
        key = _question_key(s.get("question"))
        if key in pool:
            raise SystemExit(f"Duplicate question in pool, cannot key by text: {_short(key)}")
        pool[key] = [citation_entry(c) for c in (s.get("citations") or [])]
    return inter_rater_service.project_name, pool


def report_years(label: str, pool: dict, year: str) -> None:
    flagged = [e for entries in pool.values() for e in off_year(entries, year)]
    prompts = sum(1 for entries in pool.values() if off_year(entries, year))
    distinct = {e["sha"] for e in flagged}
    print(f"{label}: {len(flagged)} citations dated outside {year} "
          f"({len(distinct)} distinct passages) across {prompts} prompts")
    for date in sorted({e["date"] for e in flagged}):
        print(f"    {date!r}")


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    snap = sub.add_parser("snapshot")
    snap.add_argument("--out", required=True)
    cmp_ = sub.add_parser("compare")
    cmp_.add_argument("--baseline", required=True)
    for p in (snap, cmp_):
        p.add_argument("--year", help="Count citations dated in any other year")
    args = parser.parse_args()

    project, pool = await read_pool()
    print(f"Project: {project}, {len(pool)} prompts")

    if args.cmd == "snapshot":
        out = Path(args.out).expanduser()
        if out.exists():
            print(f"Refusing to overwrite {out}")
            return 1
        out.write_text(json.dumps({
            "project": project,
            "created": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "prompts": pool,
        }, indent=1))
        print(f"Wrote {out}")
        if args.year:
            report_years("Snapshot", pool, args.year)
        return 0

    baseline_file = json.loads(Path(args.baseline).expanduser().read_text())
    baseline = baseline_file["prompts"]
    print(f"Baseline: {baseline_file['project']}, {len(baseline)} prompts, "
          f"created {baseline_file['created']}")
    result = compare(baseline, pool)
    print(f"\nIdentical citation lists:  {len(result['identical'])} of {len(baseline)}")
    print(f"Same passages, new order:  {len(result['reordered'])}")
    print(f"Different passages:        {len(result['changed'])}")
    print(f"Missing from current pool: {len(result['missing'])}")
    print(f"New in current pool:       {len(result['added'])}")
    for label in ("reordered", "changed", "missing", "added"):
        for question in result[label]:
            print(f"  {label:9s}  {_short(question)}")

    if args.year:
        print()
        report_years("Baseline", baseline, args.year)
        report_years("Current ", pool, args.year)

    if result["reordered"] or result["changed"] or result["missing"] or result["added"]:
        print("\nFAIL — the reseeded pool does not serve the same passages.")
        return 1
    print("\nOK — every prompt serves the same passages in the same order.")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
