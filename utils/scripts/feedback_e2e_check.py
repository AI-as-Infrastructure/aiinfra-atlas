"""
End-to-end check of the feedback path: app endpoint -> span lookup -> Phoenix.

Runs the ATLAS app in-process (FastAPI TestClient) against a throwaway Phoenix
project and a scratch Redis database, so the live service, its project and its
keyspace are untouched:

1. POST /api/ask/stream with telemetry opted in: one real answer (one LLM
   call), streamed to completion with its references.
2. POST /api/feedback for that answer, as the chat view's extended feedback
   form sends it.
3. Read Phoenix: the answer's response span exists, carries the qa_id, and
   holds each submitted rating with the submitted score.

Then deletes the project. Inter-rater submissions are not covered: they need an
authenticated reviewer; `make rater-load` covers their allocation gate and
`make phoenix-load` their write load.

Usage (on the prod host, env loaded, REDIS_URL pointed at a scratch DB):
    .venv/bin/python utils/scripts/feedback_e2e_check.py [--keep]
"""

from __future__ import annotations

import argparse
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path
from urllib.parse import quote

PROJECT_PREFIX = "ATLAS-FeedbackTest"
QUESTION = "Which sites were proposed for the federal capital in 1901?"
RATINGS = {
    "corpus_fidelity": ("Corpus Fidelity", 4),
    "citation_quality": ("Citation Quality", 3),
    "coherence": ("Coherence", 5),
    "uncertainty": ("Uncertainty", 2),
    "historical_contextualisation": ("Historical Contextualisation", 4),
    "relevance": ("Relevance Rating", 3),
}


def env(name: str) -> str:
    value = os.getenv(name, "").strip().strip('"')
    if not value:
        raise SystemExit(f"{name} is not set")
    return value


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--project", default=f"{PROJECT_PREFIX}-{time.strftime('%Y%m%d-%H%M%S')}")
    parser.add_argument("--keep", action="store_true", help="keep the project afterwards")
    parser.add_argument("--immediate", action="store_true",
                        help="send feedback as soon as the answer ends, before Phoenix stores the span")
    args = parser.parse_args()
    if not args.project.startswith(PROJECT_PREFIX):
        raise SystemExit(f"--project must start with {PROJECT_PREFIX}")
    if os.getenv("FEEDBACK_E2E") != "1":
        raise SystemExit("Run through `make feedback-e2e`, which points REDIS_URL at a scratch DB")

    endpoint = env("PHOENIX_COLLECTOR_ENDPOINT").rstrip("/")
    api_key = env("PHOENIX_API_KEY")
    admin_key = env("PHOENIX_ADMIN_API_KEY")

    # The app reloads config/.env.<ENVIRONMENT> over the process environment
    # (backend/app.py), so overrides go in a temporary env file of their own:
    # the deployment's file plus the throwaway project and scratch Redis.
    source_env = Path("config") / f".env.{env('ENVIRONMENT').lower()}"
    if not source_env.exists():
        raise SystemExit(f"{source_env} not found; run from the repository root")
    overrides = {
        "PHOENIX_PROJECT_NAME": args.project,
        "INTER_RATER_PROJECT": args.project,
        "OTEL_RESOURCE_ATTRIBUTES": f"service.name=atlas,project.name={args.project}",
        "INTER_RATER_ENABLED": "false",
        "INTER_RATER_DEFAULT_UI": "false",
        "TELEMETRY_ENABLED": "true",
        "REDIS_URL": env("REDIS_URL"),  # the scratch DB from make feedback-e2e
    }

    import httpx

    hdr = {"Authorization": f"Bearer {api_key}"}
    r = httpx.get(f"{endpoint}/v1/projects/{quote(args.project)}", headers=hdr, timeout=30)
    if r.status_code != 404:
        raise SystemExit(f"Project {args.project} already exists (or Phoenix answered {r.status_code})")

    # A real server process, as gunicorn's workers run the app: retrieval sets
    # a SIGALRM timeout, which only works on the main thread
    # The app resolves targets, manifest and stores relative to the repo root
    repo = Path.cwd()
    if not (repo / "backend" / "app.py").exists():
        raise SystemExit("Run from the repository root (make feedback-e2e does)")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    log_path = Path(tempfile.gettempdir()) / f"{args.project}.log"
    log = open(log_path, "w")
    test_env = repo / "config" / ".env.feedback-e2e"
    fd = os.open(test_env, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(source_env.read_text())
        f.write("\n# make feedback-e2e overrides\n")
        f.writelines(f'{k}="{v}"\n' for k, v in overrides.items())
    server = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "backend.app:app", "--host", "127.0.0.1", "--port", str(port)],
        cwd=repo, env={**os.environ, "ENVIRONMENT": "feedback-e2e"}, stdout=log, stderr=subprocess.STDOUT,
    )
    base = f"http://127.0.0.1:{port}"
    app_hdr = {"Host": "localhost", "X-Telemetry-Opt-In": "true"}

    session_id, qa_id = str(uuid.uuid4()), str(uuid.uuid4())
    failures: list[str] = []
    print(f"Phoenix: {endpoint}   project: {args.project}   qa_id: {qa_id}")
    print(f"App: {base} (log {log_path})")
    try:
        deadline = time.monotonic() + 300
        while True:
            if server.poll() is not None:
                raise SystemExit(f"App exited during startup; see {log_path}")
            try:
                if httpx.get(f"{base}/api/health", headers=app_hdr, timeout=5).status_code == 200:
                    break
            except httpx.HTTPError:
                pass
            if time.monotonic() > deadline:
                raise SystemExit(f"App did not start in 300s; see {log_path}")
            time.sleep(2)
        log.flush()
        if f"Phoenix tracing initialized for project: {args.project}" not in log_path.read_text():
            raise SystemExit(f"App is not tracing to {args.project}; refusing to write (see {log_path})")

        with httpx.Client(base_url=base, headers=app_hdr, timeout=300) as client:
            # 1. one real answer
            t0 = time.monotonic()
            events = []
            with client.stream("POST", "/api/ask/stream",
                               json={"question": QUESTION, "session_id": session_id, "qa_id": qa_id}) as resp:
                if resp.status_code != 200:
                    raise SystemExit(f"/api/ask/stream returned {resp.status_code}")
                event = None
                for line in resp.iter_lines():
                    if line.startswith("event:"):
                        event = line.split(":", 1)[1].strip()
                    elif line.startswith("data:"):
                        events.append(event or "message")
                        if event == "error":
                            print(f"    error event: {line[5:].strip()[:300]}")
                    elif not line:
                        event = None
            print(f"[1] answer streamed in {time.monotonic() - t0:.1f}s; events: "
                  f"{', '.join(sorted(set(events)))}")
            if "complete" not in events:
                failures.append("answer stream had no complete event")
            if "error" in events:
                failures.append("answer stream sent an error event")

            # A person reads the answer before rating it: wait until Phoenix
            # holds the response span (feedback sent sooner gets a 404)
            t1 = time.monotonic()
            while not args.immediate and time.monotonic() - t1 < 60:
                r = httpx.get(f"{endpoint}/v1/projects/{quote(args.project)}/spans",
                              headers=hdr, params={"limit": 1000}, timeout=60)
                if r.status_code == 200 and any(
                        sp["name"] == "com.atlas.rag.generation.response"
                        and sp.get("attributes", {}).get("qa_id") == qa_id for sp in r.json().get("data", [])):
                    break
                time.sleep(1)
            if not args.immediate:
                print(f"    response span stored in Phoenix after {time.monotonic() - t1:.1f}s")

            # 2. feedback, as the extended feedback form sends it
            payload = {"session_id": session_id, "qa_id": qa_id, "feedback_type": "extended",
                       "feedback_text": "feedback-e2e check"}
            payload.update({field: score for field, (_, score) in RATINGS.items()})
            payload.update({f"{f}_comments": "feedback-e2e" for f, (_, s) in RATINGS.items() if s in (1, 2, 5)})
            t2 = time.monotonic()
            resp = client.post("/api/feedback", json=payload)
            print(f"    feedback answered in {time.monotonic() - t2:.1f}s")
            body = resp.json() if resp.headers.get("content-type", "").startswith("application/json") else {}
            print(f"[2] /api/feedback -> {resp.status_code} {json.dumps(body)[:160]}")
            if resp.status_code != 200 or body.get("status") != "success":
                failures.append(f"feedback submission failed: {resp.status_code} {body.get('status')}")

        # Stop the app: shutdown flushes its trace exporter
        server.terminate()
        server.wait(timeout=60)

        # 3. what Phoenix holds
        response_span, annotations = None, []
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            r = httpx.get(f"{endpoint}/v1/projects/{quote(args.project)}/spans",
                          headers=hdr, params={"limit": 1000}, timeout=60)
            if r.status_code == 200:
                spans = r.json().get("data", [])
                response_span = next((s for s in spans if s["name"] == "com.atlas.rag.generation.response"
                                      and s.get("attributes", {}).get("qa_id") == qa_id), None)
                if response_span:
                    a = httpx.get(f"{endpoint}/v1/projects/{quote(args.project)}/span_annotations",
                                  headers=hdr, params={"span_ids": response_span["context"]["span_id"],
                                                       "limit": 1000}, timeout=60)
                    a.raise_for_status()
                    annotations = a.json().get("data", [])
                    if len(annotations) >= len(RATINGS):
                        break
            time.sleep(2)

        if not response_span:
            failures.append("no response span with this qa_id in Phoenix")
        # Feedback for this answer on any span: a fallback lands it elsewhere
        a = httpx.get(f"{endpoint}/v1/projects/{quote(args.project)}/spans",
                      headers=hdr, params={"limit": 1000}, timeout=60)
        project_spans = {sp["context"]["span_id"] for sp in a.json().get("data", [])} if a.status_code == 200 else set()
        if annotations and response_span is None:
            failures.append("annotations not on the response span")
        print(f"    spans in project: {len(project_spans)}")
        names = {a["name"]: a for a in annotations}
        print(f"[3] response span {'found' if response_span else 'MISSING'}; "
              f"{len(annotations)} annotations: {', '.join(sorted(names))}")
        for field, (name, score) in RATINGS.items():
            got = names.get(name)
            if not got:
                failures.append(f"annotation '{name}' missing")
            elif (got.get("result") or {}).get("score") != score:
                failures.append(f"annotation '{name}' score {(got.get('result') or {}).get('score')} != {score}")
            elif (got.get("metadata") or {}).get("qa_id") != qa_id:
                failures.append(f"annotation '{name}' has the wrong qa_id")
        if "User Comment" not in names:
            failures.append("annotation 'User Comment' missing")
    finally:
        if server.poll() is None:
            server.terminate()
            server.wait(timeout=60)
        log.close()
        test_env.unlink(missing_ok=True)
        if failures:
            print(f"App log: {log_path}")
        if args.keep:
            print(f"Kept project {args.project}")
        else:
            status = httpx.delete(f"{endpoint}/v1/projects/{quote(args.project)}",
                                  headers={"Authorization": f"Bearer {admin_key}"}, timeout=120).status_code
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
