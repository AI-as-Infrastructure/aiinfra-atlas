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

  snapshot --from-backup PARQUET --manifest JSON
                             Build the snapshot from a `make backup-prod` parquet
                             export and the pool manifest it was seeded with,
                             instead of the live project. For a pool whose
                             Phoenix project no longer exists (v0.4.0: Phoenix
                             Cloud closed; last good export 2026-11-28).

  snapshot --from-retrieval [--questions FILE]
                             Build it from retrieval alone, without asking the
                             model: each seed question through the app's
                             retriever and citation formatting, in this
                             process. No LLM calls, nothing written to Phoenix.
                             Two runs (separate processes) that compare
                             identical show retrieval is reproducible; the final
                             pool must then compare identical to them.
  compare --current FILE     Compare two snapshot files instead of the live pool.

Prompts are matched by question text, since qa_ids change on every seed.
`--year YYYY` additionally counts citations whose date carries any other year,
which is how the #79 defect shows (1895 and 1501 in a 1901 corpus).

The snapshot holds question text, hashes and dates only — no answer or passage
text. Reads Phoenix; writes only the snapshot file. `compare` exits non-zero if
any prompt is missing or any citation list differs.

Usage:
    ENV_FILE=config/.env.production make citation-snapshot OUT=~/pool_v0.4.0_citations.json
    .venv/bin/python utils/scripts/pool_citation_snapshot.py snapshot \
        --from-backup ~/data_backup/phoenix/2026/11/28/Hansard-Interrating/spans.parquet \
        --manifest ~/seed_pool_2026-10-29.json --out ~/pool_v0.4.0_citations.json --year 1901
    ENV_FILE=config/.env.production make citation-compare BASELINE=~/pool_v0.4.0_citations.json
    make retrieval-snapshot OUT=~/retrieval_a.json   # twice, then:
    make citation-compare BASELINE=~/retrieval_a.json CURRENT=~/retrieval_b.json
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
    # Hash the full passage, not the ~300-character `text` excerpt. The date is
    # top-level on stored citations; `metadata.date` covers the older shape.
    text = str(citation.get("full_content") or citation.get("content") or citation.get("text") or "")
    date = str(citation.get("date") or (citation.get("metadata") or {}).get("date") or "")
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


def read_backup(parquet: str, manifest_path: str) -> tuple[str, dict]:
    """The pool as served, rebuilt from a parquet export and its manifest."""
    import pandas as pd

    manifest = json.loads(Path(manifest_path).expanduser().read_text())
    qa_ids = set(manifest["qa_ids"])
    df = pd.read_parquet(Path(parquet).expanduser())
    qa = df["attributes.qa_id"].astype(str)
    llm = df[(df["name"] == "com.atlas.rag.generation.response") & qa.isin(qa_ids)]
    refs = df[(df["name"] == "com.atlas.rag.references") & qa.isin(qa_ids)]
    citations = {str(r["attributes.qa_id"]): json.loads(r["attributes.citations"])
                 for _, r in refs.iterrows() if isinstance(r.get("attributes.citations"), str)}

    missing = qa_ids - set(llm["attributes.qa_id"].astype(str)) | qa_ids - set(citations)
    if missing:
        raise SystemExit(f"{len(missing)} manifest prompts lack an answer or citation "
                         f"span in {parquet}; the backup cannot stand in for the pool.")
    pool = {}
    for _, r in llm.iterrows():
        key = _question_key(r["attributes.input.value"])
        if key in pool:
            raise SystemExit(f"Duplicate question in backup, cannot key by text: {_short(key)}")
        pool[key] = [citation_entry(c) for c in citations[str(r["attributes.qa_id"])]]
    return f"{manifest.get('project')} (backup {parquet}, manifest {manifest.get('created', '?')})", pool


def read_retrieval(questions_file: str) -> tuple[str, dict]:
    """The citation lists the app would attach, from retrieval alone (query.py's path)."""
    import os
    import uuid

    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from backend.modules.config import get_citation_limit, get_retriever, get_search_k, initialize_config
    from backend.modules.document_retrieval import retrieve_documents
    from backend.modules.manifest_context import get_manifest_document, looks_like_manifest_question
    from backend.retrievers.hansard_retriever import format_document_for_citation

    initialize_config()
    data = json.loads(Path(questions_file).expanduser().read_text())
    questions = data.get("questions") if isinstance(data, dict) else data
    search_k, citation_limit = get_search_k(), get_citation_limit()
    pool = {}
    for i, q in enumerate(questions, 1):
        key = _question_key(q["question"])
        if key in pool:
            raise SystemExit(f"Duplicate question, cannot key by text: {_short(key)}")
        docs = retrieve_documents(query=q["question"], retriever=get_retriever(), k=search_k,
                                  corpus_filter=q["corpus_filter"], session_id=str(uuid.uuid4()),
                                  create_parent_span=False)
        if looks_like_manifest_question(q["question"]):
            manifest_doc = get_manifest_document()
            if manifest_doc is not None:
                docs = [manifest_doc] + list(docs)
        pool[key] = [citation_entry(format_document_for_citation(d, n))
                     for n, d in enumerate(docs[:citation_limit])]
        print(f"  [{i}/{len(questions)}] {len(pool[key])} passages  {_short(key, 70)}", flush=True)
    label = (f"retrieval ({questions_file}, SEARCH_K={search_k}, CITATION_LIMIT={citation_limit}, "
             f"PYTHONHASHSEED={os.getenv('PYTHONHASHSEED', 'random')})")
    return label, pool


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
    snap.add_argument("--from-backup", help="parquet export to read instead of Phoenix")
    snap.add_argument("--manifest", help="pool manifest the backup was seeded with")
    snap.add_argument("--from-retrieval", action="store_true", help="retrieval only, no LLM")
    snap.add_argument("--questions", default="data/seed_questions.json")
    cmp_ = sub.add_parser("compare")
    cmp_.add_argument("--baseline", required=True)
    cmp_.add_argument("--current", help="snapshot file to compare instead of the live pool")
    for p in (snap, cmp_):
        p.add_argument("--year", help="Count citations dated in any other year")
    args = parser.parse_args()

    if args.cmd == "snapshot" and args.from_backup and args.from_retrieval:
        parser.error("--from-backup or --from-retrieval, not both")
    if args.cmd == "snapshot" and args.out and Path(args.out).expanduser().exists():
        print(f"Refusing to overwrite {args.out}")
        return 1
    if getattr(args, "from_backup", None):
        if not args.manifest:
            parser.error("--from-backup needs --manifest")
        project, pool = read_backup(args.from_backup, args.manifest)
    elif getattr(args, "from_retrieval", False):
        project, pool = read_retrieval(args.questions)
    elif getattr(args, "current", None):
        current_file = json.loads(Path(args.current).expanduser().read_text())
        project, pool = f"{current_file['project']} ({args.current})", current_file["prompts"]
    else:
        project, pool = await read_pool()
    print(f"Project: {project}, {len(pool)} prompts")

    if args.cmd == "snapshot":
        out = Path(args.out).expanduser()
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
