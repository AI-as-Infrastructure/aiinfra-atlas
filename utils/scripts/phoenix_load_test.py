"""
Load test the ATLAS -> Phoenix write path on a throwaway project.

Writes what ATLAS writes, at the study's peak, to a project that must not
exist beforehand, then checks every write landed exactly once and deletes the
project:

1. Traces: answer traces of six spans each (pipeline, guardrails, retrieval,
   generation, generation.response, references), sent through the
   OpenTelemetry OTLP/HTTP exporter as the app sends them. The references span
   carries a realistic citation payload.
2. Annotation burst: REVIEWERS reviewers start together and submit their
   ratings back to back (no think time unless --think). Each rating is one
   POST of six annotations to /v1/span_annotations?sync=true, named
   "[inter-rating-k] ..." as the app names them. Ratings are allocated so each
   answer gets MAX_RATINGS distinct rating numbers, as in the study
   (pool x MAX_RATINGS = REVIEWERS x SESSIONS).
3. Background answers keep arriving during the burst.

Pass: no write errors, every answer's response span visible, annotation count
exactly ratings x 6, no (span, name) pair twice, MAX_RATINGS distinct numbers
per answer. Reports latency, Phoenix memory and database growth.

Usage (on the prod host, env loaded):
    .venv/bin/python utils/scripts/phoenix_load_test.py [--answers 100]
        [--reviewers 20] [--sessions 20] [--max-ratings 4] [--background 40]
        [--think 0] [--keep]

Needs PHOENIX_COLLECTOR_ENDPOINT, PHOENIX_API_KEY (writes) and
PHOENIX_ADMIN_API_KEY (project deletion).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import random
import statistics
import subprocess
import sys
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote

import httpx

PROJECT_PREFIX = "ATLAS-LoadTest"
ANNOTATIONS_PER_RATING = 6
RATING_NAMES = (
    "Corpus Fidelity",
    "Citation Quality",
    "Relevance Rating",
    "Coherence",
    "Uncertainty",
    "Historical Contextualisation",
)
LOREM = (
    "Mr SPEAKER said the honorable member had asked whether the Government "
    "intended to proceed with the measure during the present session. "
)


def env(name: str) -> str:
    value = os.getenv(name, "").strip().strip('"')
    if not value:
        raise SystemExit(f"{name} is not set")
    return value


def text(chars: int) -> str:
    return (LOREM * (chars // len(LOREM) + 1))[:chars]


# ---------------------------------------------------------------- traces

def make_tracer(endpoint: str, api_key: str, project: str):
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    provider = TracerProvider(
        resource=Resource.create({
            "service.name": "atlas-load-test",
            "project.name": project,
            "openinference.project.name": project,
        })
    )
    # Same headers as the app (backend/telemetry/core.py otlp_headers)
    exporter = OTLPSpanExporter(
        endpoint=f"{endpoint}/v1/traces",
        headers={"authorization": f"Bearer {api_key}", "project_name": project},
    )
    provider.add_span_processor(BatchSpanProcessor(exporter, max_queue_size=8192))
    return provider, provider.get_tracer("atlas-load-test")


def send_answer(tracer, index: int) -> str:
    """One answer trace shaped like the app's; returns the response span id."""
    qa_id = f"load-{index}-{uuid.uuid4().hex[:8]}"
    session_id = f"load-session-{uuid.uuid4().hex[:12]}"
    citations = [
        {
            "idx": i,
            "title": f"Document 1901_au::Day {i}.txt::p{1000 + i}::c{i % 5}",
            "date": "1901",
            "text": text(300),
            "content": text(1000),
            "full_content": text(1000),
        }
        for i in range(20)
    ]
    answer = text(1900) + " [1] [2] [3]"
    with tracer.start_as_current_span("com.atlas.rag.pipeline") as root:
        root.set_attribute("session.id", session_id)
        root.set_attribute("qa_id", qa_id)
        root.set_attribute("input.value", "Which sites were proposed for the federal capital?")
        root.set_attribute("system_prompt", text(6000))
        with tracer.start_as_current_span("com.atlas.guardrails.sensitivity") as s:
            s.set_attribute("qa_id", qa_id)
        with tracer.start_as_current_span("com.atlas.rag.retrieval") as s:
            s.set_attribute("qa_id", qa_id)
            s.set_attribute("document_count", 20)
        with tracer.start_as_current_span("com.atlas.rag.generation") as s:
            s.set_attribute("qa_id", qa_id)
            s.set_attribute("output.value", answer)
            with tracer.start_as_current_span("com.atlas.rag.generation.response") as r:
                r.set_attribute("qa_id", qa_id)
                r.set_attribute("session.id", session_id)
                r.set_attribute("output.value", answer)
                response_span_id = format(r.get_span_context().span_id, "016x")
        with tracer.start_as_current_span("com.atlas.rag.references") as s:
            s.set_attribute("qa_id", qa_id)
            s.set_attribute("citations", json.dumps(citations))
        root.set_attribute("output.value", answer)
    return response_span_id


def send_answers(tracer, count: int, workers: int, start: int = 0) -> list[str]:
    with ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(lambda i: send_answer(tracer, i), range(start, start + count)))


# ---------------------------------------------------------------- Phoenix REST

def headers(api_key: str) -> dict:
    return {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}


def project_exists(endpoint: str, api_key: str, project: str) -> bool:
    r = httpx.get(f"{endpoint}/v1/projects/{quote(project)}", headers=headers(api_key), timeout=30)
    if r.status_code == 404:
        return False
    r.raise_for_status()
    return True


def visible_span_ids(endpoint: str, api_key: str, project: str) -> set[str]:
    ids, cursor = set(), None
    with httpx.Client(timeout=60) as client:
        while True:
            params = {"limit": 1000}
            if cursor:
                params["cursor"] = cursor
            r = client.get(f"{endpoint}/v1/projects/{quote(project)}/spans",
                           headers=headers(api_key), params=params)
            if r.status_code == 404:  # created by the first ingested span
                return ids
            r.raise_for_status()
            body = r.json()
            ids.update(s["context"]["span_id"] for s in body.get("data", []))
            cursor = body.get("next_cursor")
            if not cursor:
                return ids


def wait_for_spans(endpoint, api_key, project, wanted: set[str], timeout: float) -> tuple[float, int]:
    """Seconds until every wanted span is queryable, and how many were missing at the end."""
    start = time.monotonic()
    missing = wanted
    while time.monotonic() - start < timeout:
        missing = wanted - visible_span_ids(endpoint, api_key, project)
        if not missing:
            return time.monotonic() - start, 0
        time.sleep(2)
    return time.monotonic() - start, len(missing)


def fetch_annotations(endpoint, api_key, project, span_ids: list[str]) -> list[dict]:
    out = []
    with httpx.Client(timeout=60) as client:
        for i in range(0, len(span_ids), 50):
            cursor = None
            while True:
                params = [("span_ids", s) for s in span_ids[i:i + 50]] + [("limit", "1000")]
                if cursor:
                    params.append(("cursor", cursor))
                r = client.get(f"{endpoint}/v1/projects/{quote(project)}/span_annotations",
                               headers=headers(api_key), params=params)
                r.raise_for_status()
                body = r.json()
                out.extend(body.get("data", []))
                cursor = body.get("next_cursor")
                if not cursor:
                    break
    return out


def delete_project(endpoint: str, admin_key: str, project: str) -> int:
    r = httpx.delete(f"{endpoint}/v1/projects/{quote(project)}", headers=headers(admin_key), timeout=120)
    return r.status_code


# ---------------------------------------------------------------- annotation burst

def allocation(answers: int, reviewers: int, sessions: int, max_ratings: int) -> list[list[tuple[int, int]]]:
    """Per reviewer, (answer index, rating number) pairs; each answer gets max_ratings numbers."""
    if answers * max_ratings != reviewers * sessions:
        raise SystemExit(
            f"answers x max_ratings ({answers * max_ratings}) must equal "
            f"reviewers x sessions ({reviewers * sessions}), as in the study"
        )
    plan = []
    for r in range(reviewers):
        slots = []
        for j in range(sessions):
            k = r * sessions + j
            slots.append((k % answers, k // answers + 1))
        plan.append(slots)
    return plan


def rating_payload(span_id: str, rating_number: int, reviewer: int) -> dict:
    stamp = int(time.time() * 1000)
    rater = f"anon_load{reviewer:04d}"
    return {"data": [
        {
            "id": f"inter_rater_{rater}_{rating_number}_{span_id}_{stamp}_{n}",
            "name": f"[inter-rating-{rating_number}] {name}",
            "span_id": span_id,
            "annotator_kind": "HUMAN",
            "result": {"label": str(score), "score": score, "explanation": text(120)},
            "metadata": {
                "is_inter_rater": True,
                "feedback_type": "inter_rater",
                "original_span_id": span_id,
                "rater_id": rater,
                "inter_rater_number": rating_number,
            },
        }
        for n, (name, score) in enumerate(zip(RATING_NAMES, [random.randint(1, 5) for _ in RATING_NAMES]))
    ]}


async def reviewer_task(client, endpoint, api_key, reviewer, slots, span_ids, think, start_gate, results):
    await start_gate.wait()
    for answer, number in slots:
        payload = rating_payload(span_ids[answer], number, reviewer)
        t0 = time.monotonic()
        try:
            r = await client.post(f"{endpoint}/v1/span_annotations?sync=true",
                                  headers=headers(api_key), json=payload)
            results.append((time.monotonic() - t0, r.status_code, r.text[:200] if r.status_code != 200 else ""))
        except httpx.HTTPError as e:
            results.append((time.monotonic() - t0, 0, type(e).__name__))
        if think:
            await asyncio.sleep(random.uniform(0, 2 * think))


async def annotation_burst(endpoint, api_key, plan, span_ids, think) -> tuple[list, float]:
    results: list = []
    gate = asyncio.Event()
    limits = httpx.Limits(max_connections=len(plan) + 4)
    async with httpx.AsyncClient(timeout=60, limits=limits) as client:
        tasks = [
            asyncio.create_task(reviewer_task(client, endpoint, api_key, r, slots, span_ids, think, gate, results))
            for r, slots in enumerate(plan)
        ]
        t0 = time.monotonic()
        gate.set()
        await asyncio.gather(*tasks)
        return results, time.monotonic() - t0


# ---------------------------------------------------------------- host metrics

def phoenix_memory_mb() -> float | None:
    try:
        out = subprocess.run(["systemctl", "show", "phoenix", "-p", "MemoryCurrent", "--value"],
                             capture_output=True, text=True, timeout=10).stdout.strip()
        return int(out) / 1e6 if out.isdigit() else None
    except (OSError, subprocess.SubprocessError):
        return None


def db_size_mb() -> float | None:
    path = os.getenv("PHOENIX_DB_PATH", "").strip().strip('"')
    if not path:
        return None
    total = 0
    for suffix in ("", "-wal", "-shm"):
        p = Path(path + suffix)
        if p.exists():
            total += p.stat().st_size
    return total / 1e6


def pct(values: list[float], q: float) -> float:
    values = sorted(values)
    return values[min(len(values) - 1, int(round(q * (len(values) - 1))))]


# ---------------------------------------------------------------- main

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--project", default=f"{PROJECT_PREFIX}-{time.strftime('%Y%m%d-%H%M%S')}")
    parser.add_argument("--answers", type=int, default=100, help="answers in the rated pool")
    parser.add_argument("--reviewers", type=int, default=20)
    parser.add_argument("--sessions", type=int, default=20, help="ratings per reviewer")
    parser.add_argument("--max-ratings", type=int, default=4, help="ratings per answer")
    parser.add_argument("--background", type=int, default=40, help="answers sent during the burst")
    parser.add_argument("--workers", type=int, default=16, help="threads sending traces (gunicorn workers)")
    parser.add_argument("--think", type=float, default=0.0, help="mean seconds between a reviewer's ratings")
    parser.add_argument("--keep", action="store_true", help="keep the project afterwards")
    args = parser.parse_args()

    if not args.project.startswith(PROJECT_PREFIX):
        raise SystemExit(f"--project must start with {PROJECT_PREFIX}")
    endpoint = env("PHOENIX_COLLECTOR_ENDPOINT").rstrip("/")
    api_key = env("PHOENIX_API_KEY")
    admin_key = env("PHOENIX_ADMIN_API_KEY")
    plan = allocation(args.answers, args.reviewers, args.sessions, args.max_ratings)

    if project_exists(endpoint, api_key, args.project):
        raise SystemExit(f"Project {args.project} already exists; refusing to load test into it")

    print(f"Phoenix: {endpoint}   project: {args.project}")
    mem0, db0 = phoenix_memory_mb(), db_size_mb()
    failures: list[str] = []
    provider, tracer = make_tracer(endpoint, api_key, args.project)
    try:
        # 1. the rated pool
        t0 = time.monotonic()
        pool = send_answers(tracer, args.answers, args.workers)
        provider.force_flush(timeout_millis=120_000)
        print(f"[1] {args.answers} answers exported in {time.monotonic() - t0:.1f}s (incl. flush)")
        lag, missing = wait_for_spans(endpoint, api_key, args.project, set(pool), timeout=180)
        print(f"    queryable after {lag:.1f}s; missing {missing}")
        if missing:
            failures.append(f"{missing} pool response spans never became queryable")
            return 1

        # 2 + 3. annotation burst with answers arriving alongside
        background: list[str] = []
        bg = threading.Thread(target=lambda: background.extend(
            send_answers(tracer, args.background, args.workers, start=args.answers)))
        bg.start()
        results, wall = asyncio.run(annotation_burst(endpoint, api_key, plan, pool, args.think))
        bg.join()
        provider.force_flush(timeout_millis=120_000)

        latencies = [r[0] for r in results]
        errors = [r for r in results if r[1] != 200]
        print(f"[2] {len(results)} ratings ({len(results) * ANNOTATIONS_PER_RATING} annotations) "
              f"from {args.reviewers} reviewers in {wall:.1f}s "
              f"({len(results) / wall:.1f} ratings/s)")
        print(f"    latency p50 {pct(latencies, .5):.2f}s  p95 {pct(latencies, .95):.2f}s  "
              f"max {max(latencies):.2f}s;  errors {len(errors)}")
        for e in errors[:5]:
            print(f"    error: status {e[1]} {e[2]}")
        if errors:
            failures.append(f"{len(errors)} annotation writes failed")

        lag, missing = wait_for_spans(endpoint, api_key, args.project, set(background), timeout=180)
        print(f"[3] {args.background} background answers queryable after {lag:.1f}s; missing {missing}")
        if missing:
            failures.append(f"{missing} background response spans never became queryable")

        # verification
        annotations = fetch_annotations(endpoint, api_key, args.project, pool)
        expected = args.reviewers * args.sessions * ANNOTATIONS_PER_RATING
        pairs = [(a["span_id"], a["name"]) for a in annotations]
        duplicates = len(pairs) - len(set(pairs))
        numbers: dict[str, set] = {}
        for a in annotations:
            numbers.setdefault(a["span_id"], set()).add((a.get("metadata") or {}).get("inter_rater_number"))
        short = sum(1 for s in pool if len(numbers.get(s, ())) != args.max_ratings)
        print(f"[v] annotations {len(annotations)} of {expected}; duplicate (span, name) {duplicates}; "
              f"answers without {args.max_ratings} distinct ratings {short}")
        if len(annotations) != expected:
            failures.append(f"annotation count {len(annotations)} != {expected}")
        if duplicates:
            failures.append(f"{duplicates} duplicate annotations")
        if short:
            failures.append(f"{short} answers lack {args.max_ratings} distinct ratings")
    finally:
        provider.shutdown()
        mem1, db1 = phoenix_memory_mb(), db_size_mb()
        if mem0 is not None and mem1 is not None:
            print(f"[m] Phoenix memory {mem0:.0f} -> {mem1:.0f} MB")
        if db0 is not None and db1 is not None:
            print(f"[m] Phoenix database {db0:.1f} -> {db1:.1f} MB")
        if args.keep:
            print(f"Kept project {args.project}")
        else:
            status = delete_project(endpoint, admin_key, args.project)
            print(f"Deleted project {args.project}: HTTP {status}")
            if status not in (204, 404):
                failures.append(f"project deletion returned {status}")

    if failures:
        print("\nFAIL:\n  " + "\n  ".join(failures))
        return 1
    print("\nPASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
