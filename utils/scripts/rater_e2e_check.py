"""
End-to-end check of inter-rating: seed -> allocation -> reviewer submissions -> Phoenix.

Runs the ATLAS app as its own process against a throwaway Phoenix project, a
scratch Redis database and a temporary manifest, so the live service, its
project, its keyspace and data/seed_pool.json are untouched. Cloudflare Access
is simulated: the app runs with AUTH_METHOD=cloudflare and test team/audience
values, and its JWKS fetch (`auth._get_cloudflare_jwks`) is replaced with a
test RSA key, so the real JWT verification runs on test tokens.

1. Seed a few real questions through /api/ask/stream (seed_questions.py) into
   a temporary manifest; wait until Phoenix holds every answer.
2. A forged token (wrong key) is refused.
3. Each reviewer, in turn: stats, sessions (claims a cohort slot), submits all
   six scales with rationales, a fault and its rationale through /api/feedback
   as the playback view sends them; a repeat submission is refused; history,
   stats and sessions reflect the ratings.
4. An extra reviewer submitting to a fully rated answer is refused.
5. Phoenix: each pooled answer's response span carries one
   `[inter-rating-N] <scale>` group per reviewer, N = 1..reviewers, with the
   submitted scores, rationales, fault and rater identity; no email anywhere.
6. `rater-check` and `citation-check` scripts on the small pool.

Then deletes the project. Allocation: answers x reviewers = reviewers x answers
(max ratings = reviewers, sessions per user = answers), so the design is
balanced and every reviewer rates every answer.

Usage (on the prod host, through make):
    make rater-e2e [ARGS="--answers 3 --reviewers 4 --keep"]
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path
from urllib.parse import quote

PROJECT_PREFIX = "ATLAS-RaterTest"
TEAM_DOMAIN = "rater-e2e.invalid"
EMAIL_DOMAIN = "example.invalid"
KID = "rater-e2e"
SCALES = {
    "corpus_fidelity": ("Corpus Fidelity", "Corpus Fidelity Comment"),
    "citation_quality": ("Citation Quality", "Citation Quality Comment"),
    "relevance": ("Relevance Rating", "Relevance Comment"),
    "coherence": ("Coherence", "Coherence Comment"),
    "uncertainty": ("Uncertainty", "Uncertainty Comment"),
    "historical_contextualisation": ("Historical Contextualisation", "Historical Contextualisation Comment"),
}
FAULTS = ("hallucination", "harmful_handling")


def env(name: str) -> str:
    value = os.getenv(name, "").strip().strip('"')
    if not value:
        raise SystemExit(f"{name} is not set")
    return value


def serve(port: int) -> None:
    """App process: patch the Cloudflare JWKS fetch to the test key, then run uvicorn."""
    if os.getenv("RATER_E2E") != "1" or os.getenv("ENVIRONMENT") != "rater-e2e":
        raise SystemExit("--serve is for rater_e2e_check.py's own app process only")
    sys.path.insert(0, str(Path.cwd()))
    import uvicorn
    from backend.modules import auth

    jwks = json.loads(Path(env("RATER_E2E_JWKS")).read_text())

    def test_jwks(team_domain: str, force_refresh: bool = False):
        if team_domain != TEAM_DOMAIN:
            raise RuntimeError(f"unexpected team domain {team_domain}")
        return jwks

    auth._get_cloudflare_jwks = test_jwks
    # One process, main thread: retrieval's SIGALRM timeout needs it
    uvicorn.run("backend.app:app", host="127.0.0.1", port=port, log_level="info")


def make_keys():
    import jwt
    from cryptography.hazmat.primitives.asymmetric import rsa

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    jwk = jwt.algorithms.RSAAlgorithm.to_jwk(key.public_key(), as_dict=True)
    jwk.update({"kid": KID, "alg": "RS256", "use": "sig"})
    return key, {"keys": [jwk]}


def make_token(key, audience: str, email: str) -> str:
    import jwt

    now = int(time.time())
    claims = {"aud": [audience], "iss": f"https://{TEAM_DOMAIN}", "email": email,
              "sub": str(uuid.uuid5(uuid.NAMESPACE_URL, email)), "type": "app",
              "iat": now, "nbf": now, "exp": now + 3 * 3600}
    return jwt.encode(claims, key, algorithm="RS256", headers={"kid": KID})


def scores_for(reviewer: int, answer: int) -> dict:
    # Distinct across reviewers for every answer, and spanning 1..5
    return {scale: (reviewer + answer + k) % 5 + 1 for k, scale in enumerate(SCALES)}


def tag(reviewer: int, answer: int) -> str:
    return f"rater-e2e r{reviewer} a{answer}"


def payload_for(session: dict, reviewer: int, answer: int) -> dict:
    """As InterRaterPlayback.vue submitFeedback builds it."""
    fault = FAULTS[reviewer % 2]
    data = {
        "session_id": session["session_id"], "qa_id": session["qa_id"],
        **scores_for(reviewer, answer),
        "faults": {f: f == fault for f in FAULTS},
        "is_inter_rater": True, "original_span_id": session["span_id"],
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "question": session.get("question"), "answer": session.get("answer"),
        "citations": session.get("citations") or [], "feedback_type": "inter_rater",
        "faults_rationale": f"{tag(reviewer, answer)} fault",
    }
    data.update({f"{scale}_comments": f"{tag(reviewer, answer)} {scale}" for scale in SCALES})
    return data


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--serve", type=int, help=argparse.SUPPRESS)
    parser.add_argument("--project", default=f"{PROJECT_PREFIX}-{time.strftime('%Y%m%d-%H%M%S')}")
    parser.add_argument("--answers", type=int, default=3, help="questions to seed (first N of the seed file)")
    parser.add_argument("--reviewers", type=int, default=4)
    parser.add_argument("--file", default="data/seed_questions.json")
    parser.add_argument("--keep", action="store_true", help="keep the project afterwards")
    args = parser.parse_args()
    if args.serve:
        serve(args.serve)
        return 0
    if not args.project.startswith(PROJECT_PREFIX):
        raise SystemExit(f"--project must start with {PROJECT_PREFIX}")
    if os.getenv("RATER_E2E") != "1":
        raise SystemExit("Run through `make rater-e2e`, which points REDIS_URL at a scratch DB")
    if not 1 <= args.answers <= 10 or not 2 <= args.reviewers <= 8:
        raise SystemExit("--answers 1..10, --reviewers 2..8")

    endpoint = env("PHOENIX_COLLECTOR_ENDPOINT").rstrip("/")
    api_key = env("PHOENIX_API_KEY")
    admin_key = env("PHOENIX_ADMIN_API_KEY")
    env("ANONYMOUS_ID_SALT")
    repo = Path.cwd()
    if not (repo / "backend" / "app.py").exists():
        raise SystemExit("Run from the repository root (make rater-e2e does)")
    source_env = repo / "config" / f".env.{env('ENVIRONMENT').lower()}"
    if not source_env.exists():
        raise SystemExit(f"{source_env} not found")

    import httpx

    hdr = {"Authorization": f"Bearer {api_key}"}
    proj = f"{endpoint}/v1/projects/{quote(args.project)}"
    r = httpx.get(proj, headers=hdr, timeout=30)
    if r.status_code != 404:
        raise SystemExit(f"Project {args.project} already exists (or Phoenix answered {r.status_code})")

    work = Path(tempfile.mkdtemp(prefix="rater-e2e-"))
    manifest = work / "seed_pool.json"
    if manifest.resolve() == (repo / "data" / "seed_pool.json").resolve():
        raise SystemExit("refusing to use the study manifest")
    audience = uuid.uuid4().hex
    key, jwks = make_keys()
    (work / "jwks.json").write_text(json.dumps(jwks))
    overrides = {
        "PHOENIX_PROJECT_NAME": args.project,
        "INTER_RATER_PROJECT": args.project,
        "OTEL_RESOURCE_ATTRIBUTES": f"service.name=atlas,project.name={args.project}",
        "TELEMETRY_ENABLED": "true",
        "INTER_RATER_ENABLED": "true",
        "INTER_RATER_DEFAULT_UI": "true",
        "INTER_RATER_MAX_RATINGS": str(args.reviewers),
        "INTER_RATER_REVIEWERS": str(args.reviewers),
        "INTER_RATER_SESSIONS_PER_USER": str(args.answers),
        "INTER_RATER_POOL_MANIFEST": str(manifest),
        "AUTH_METHOD": "cloudflare",
        "CLOUDFLARE_TEAM_DOMAIN": TEAM_DOMAIN,
        "CLOUDFLARE_ACCESS_AUD": audience,
        "REDIS_URL": env("REDIS_URL"),  # the scratch DB from make rater-e2e
    }
    script_env = {**os.environ, **overrides}

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    log_path = work / "app.log"
    log = open(log_path, "w")
    # The app reloads config/.env.<ENVIRONMENT> over the process environment
    test_env = repo / "config" / ".env.rater-e2e"
    fd = os.open(test_env, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(source_env.read_text())
        f.write("\n# make rater-e2e overrides\n")
        f.writelines(f'{k}="{v}"\n' for k, v in overrides.items())
    server = subprocess.Popen(
        [sys.executable, __file__, "--serve", str(port)], cwd=repo,
        env={**os.environ, "ENVIRONMENT": "rater-e2e", "RATER_E2E": "1",
             "RATER_E2E_JWKS": str(work / "jwks.json")},
        stdout=log, stderr=subprocess.STDOUT,
    )
    base = f"http://127.0.0.1:{port}"
    base_hdr = {"Host": "localhost", "X-Telemetry-Opt-In": "true"}

    def reviewer_hdr(email: str, signing_key=key) -> dict:
        return {**base_hdr, "Cf-Access-Jwt-Assertion": make_token(signing_key, audience, email)}

    failures: list[str] = []

    def check(ok: bool, message: str) -> bool:
        if not ok:
            failures.append(message)
            print(f"    FAIL: {message}")
        return ok

    def spans() -> list:
        r = httpx.get(f"{proj}/spans", headers=hdr, params={"limit": 1000}, timeout=60)
        return r.json().get("data", []) if r.status_code == 200 else []

    print(f"Phoenix: {endpoint}   project: {args.project}")
    print(f"Design: {args.answers} answers x {args.reviewers} ratings = "
          f"{args.reviewers} reviewers x {args.answers} sessions")
    print(f"App: {base} (log {log_path})")
    try:
        deadline = time.monotonic() + 300
        while True:
            if server.poll() is not None:
                raise SystemExit(f"App exited during startup; see {log_path}")
            try:
                if httpx.get(f"{base}/api/health", headers=base_hdr, timeout=5).status_code == 200:
                    break
            except httpx.HTTPError:
                pass
            if time.monotonic() > deadline:
                raise SystemExit(f"App did not start in 300s; see {log_path}")
            time.sleep(2)
        log.flush()
        if f"Phoenix tracing initialized for project: {args.project}" not in log_path.read_text():
            raise SystemExit(f"App is not tracing to {args.project}; refusing to write (see {log_path})")

        # 1. seed
        t0 = time.monotonic()
        seed = subprocess.run(
            [sys.executable, "utils/scripts/seed_questions.py", "--file", args.file,
             "--count", str(args.answers), "--api", base],
            cwd=repo, env=script_env, capture_output=True, text=True,
        )
        print(f"[1] seed exited {seed.returncode} in {time.monotonic() - t0:.0f}s")
        print("    " + "\n    ".join(seed.stdout.strip().splitlines()[-6:]))
        if seed.returncode != 0 or not manifest.exists():
            print(seed.stderr[-2000:])
            raise SystemExit("seeding failed")
        qa_ids = json.loads(manifest.read_text())["qa_ids"]
        t1 = time.monotonic()
        while True:
            names = {(sp["name"], sp.get("attributes", {}).get("qa_id")) for sp in spans()}
            if all(("com.atlas.rag.generation.response", q) in names
                   and ("com.atlas.rag.references", q) in names for q in qa_ids):
                break
            if time.monotonic() - t1 > 120:
                raise SystemExit("Phoenix does not hold every seeded answer and its references after 120s")
            time.sleep(2)
        print(f"    {len(qa_ids)} answers and references in Phoenix after {time.monotonic() - t1:.0f}s")

        with httpx.Client(base_url=base, timeout=300) as client:
            # 2. forged token
            from cryptography.hazmat.primitives.asymmetric import rsa
            forged = reviewer_hdr(f"forged@{EMAIL_DOMAIN}",
                                  rsa.generate_private_key(public_exponent=65537, key_size=2048))
            r = client.get("/api/inter-rater/sessions", headers=forged)
            ok = check(r.status_code == 200 and r.json().get("sessions") == [],
                       f"forged token got sessions: {r.status_code}")
            r = client.post("/api/feedback", headers=forged, json={
                "session_id": "x", "qa_id": qa_ids[0], "is_inter_rater": True,
                "original_span_id": "0" * 16, "feedback_type": "inter_rater", "relevance": 3})
            ok &= check(r.json().get("status") == "error", f"forged token submission: {r.json().get('status')}")
            print(f"[2] forged token refused: {'yes' if ok else 'NO'}")

            # 3. reviewers
            span_by_qa: dict[str, str] = {}
            for i in range(args.reviewers):
                h = reviewer_hdr(f"rater-e2e-{i}@{EMAIL_DOMAIN}")
                stats = client.get("/api/inter-rater/stats", headers=h).json()
                check(stats.get("enabled") is True and stats.get("default_ui") is True,
                      f"r{i} stats before: {stats}")
                body = client.get("/api/inter-rater/sessions", headers=h).json()
                sessions = body.get("sessions", [])
                check(len(sessions) == args.answers, f"r{i} was allocated {len(sessions)} sessions")
                check({s["qa_id"] for s in sessions} == set(qa_ids), f"r{i} sessions are not the seeded pool")
                if not sessions:
                    continue
                answer_of = {q: n for n, q in enumerate(qa_ids)}
                statuses = []
                for s in sessions:
                    span_by_qa[s["qa_id"]] = s["span_id"]
                    check("[" in (s.get("answer") or "") and s.get("citations"),
                          f"r{i} session {s['qa_id'][:8]} has no [n] or no citations")
                    r = client.post("/api/feedback", headers=h, json=payload_for(s, i, answer_of[s["qa_id"]]))
                    statuses.append(r.json().get("status"))
                check(statuses == ["success"] * len(sessions), f"r{i} submissions: {statuses}")
                again = client.post("/api/feedback", headers=h,
                                    json=payload_for(sessions[0], i, answer_of[sessions[0]["qa_id"]])).json()
                check(again.get("status") == "already_rated", f"r{i} repeat: {again.get('status')}")

                hist = client.get("/api/inter-rater/history", headers=h).json().get("ratings", [])
                check(len(hist) == args.answers, f"r{i} history has {len(hist)} ratings")
                for rating in hist:
                    n = answer_of.get(rating.get("qa_id"))
                    if not check(n is not None, f"r{i} history rating outside the pool"):
                        continue
                    check(rating.get("scores") == scores_for(i, n), f"r{i} a{n} history scores {rating.get('scores')}")
                    check(rating.get("rationales") == {sc: f"{tag(i, n)} {sc}" for sc in SCALES},
                          f"r{i} a{n} history rationales differ")
                    check(rating.get("faults") == [FAULTS[i % 2].replace("_", " ").title()],
                          f"r{i} a{n} history faults {rating.get('faults')}")
                    check(rating.get("faults_rationale") == f"{tag(i, n)} fault", f"r{i} a{n} history fault rationale")
                after = client.get("/api/inter-rater/stats", headers=h).json()
                check(after.get("completed_sessions") == args.answers and after.get("available_sessions") == 0,
                      f"r{i} stats after: completed {after.get('completed_sessions')}, "
                      f"available {after.get('available_sessions')}")
                body = client.get("/api/inter-rater/sessions", headers=h).json()
                check(body.get("sessions") == [] and body.get("completed_sessions") == args.answers,
                      f"r{i} sessions after: {len(body.get('sessions', []))} open, "
                      f"{body.get('completed_sessions')} completed")
                print(f"[3] r{i}: {len(sessions)} allocated, submissions {set(statuses)}, repeat "
                      f"{again.get('status')}, history {len(hist)}, stats completed "
                      f"{after.get('completed_sessions')}")

            # 4. capacity
            h = reviewer_hdr(f"rater-e2e-extra@{EMAIL_DOMAIN}")
            s = {"session_id": "x", "qa_id": qa_ids[0], "span_id": span_by_qa.get(qa_ids[0], "0" * 16)}
            extra = client.post("/api/feedback", headers=h, json=payload_for(s, 0, 0)).json()
            check(extra.get("status") == "session_unavailable", f"extra reviewer on a full answer: {extra.get('status')}")
            print(f"[4] extra reviewer on a fully rated answer: {extra.get('status')}")

        # Stop the app: shutdown flushes its trace exporter
        server.terminate()
        server.wait(timeout=60)

        # 5. Phoenix
        by_span = {sp["context"]["span_id"]: sp for sp in spans()}
        for n, qa in enumerate(qa_ids):
            span_id = span_by_qa.get(qa)
            sp = by_span.get(span_id)
            if not check(sp is not None and sp["name"] == "com.atlas.rag.generation.response"
                         and sp.get("attributes", {}).get("qa_id") == qa,
                         f"a{n}: allocated span is not the answer's response span"):
                continue
            r = httpx.get(f"{proj}/span_annotations", headers=hdr,
                          params={"span_ids": span_id, "limit": 1000}, timeout=60)
            r.raise_for_status()
            anns = r.json().get("data", [])
            check(EMAIL_DOMAIN not in json.dumps(anns), f"a{n}: an email reached Phoenix")
            groups: dict[int, dict] = {}
            for a in anns:
                name = a["name"]
                if not name.startswith("[inter-rating-"):
                    check(False, f"a{n}: annotation outside an inter-rating group: {name}")
                    continue
                num, base_name = name[len("[inter-rating-"):].split("] ", 1)
                groups.setdefault(int(num), {})[base_name] = a
            check(sorted(groups) == list(range(1, args.reviewers + 1)), f"a{n}: groups {sorted(groups)}")
            raters = set()
            for num, g in groups.items():
                comment = (g.get("Corpus Fidelity Comment", {}).get("result") or {}).get("explanation", "")
                try:
                    i = int(comment.split()[1][1:])
                except (IndexError, ValueError):
                    check(False, f"a{n} #{num}: cannot tell whose rating this is")
                    continue
                expected = scores_for(i, n)
                for scale, (score_name, comment_name) in SCALES.items():
                    got = (g.get(score_name, {}).get("result") or {}).get("score")
                    check(got == expected[scale], f"a{n} #{num} {score_name}: {got} != {expected[scale]}")
                    got = (g.get(comment_name, {}).get("result") or {}).get("explanation")
                    check(got == f"{tag(i, n)} {scale}", f"a{n} #{num} {comment_name} missing or wrong")
                fault = f"Fault: {FAULTS[i % 2].replace('_', ' ').title()}"
                check(fault in g, f"a{n} #{num}: '{fault}' missing")
                check((g.get("Fault Rationale", {}).get("result") or {}).get("explanation") == f"{tag(i, n)} fault",
                      f"a{n} #{num}: Fault Rationale missing or wrong")
                ids = {(a.get("metadata") or {}).get("rater_id") for a in g.values()} - {None}
                check(len(ids) == 1, f"a{n} #{num}: {len(ids)} rater ids in one group")
                origin = {(a.get("metadata") or {}).get("original_span_id") for a in g.values()} - {None}
                check(origin == {span_id}, f"a{n} #{num}: original_span_id {origin}")
                raters |= ids
            check(len(raters) == args.reviewers, f"a{n}: {len(raters)} distinct raters")
            print(f"[5] a{n} {span_id[:8]}: {len(anns)} annotations in groups {sorted(groups)}, "
                  f"{len(raters)} raters")

        # 6. the operator checks, on this pool
        for label, script in (("rater-check: pool", "inter_rater_preflight.py"),
                              ("rater-check: annotations", "inter_rater_annotation_check.py"),
                              ("citation-check", "citation_compliance_check.py")):
            out = subprocess.run([sys.executable, f"utils/scripts/{script}"], cwd=repo, env=script_env,
                                 capture_output=True, text=True)
            print(f"\n[6] {label} exited {out.returncode}")
            print("    " + "\n    ".join((out.stdout + out.stderr).strip().splitlines()))
            check(out.returncode == 0, f"{label} exited {out.returncode}")
    finally:
        if server.poll() is None:
            server.terminate()
            server.wait(timeout=60)
        log.close()
        test_env.unlink(missing_ok=True)
        if failures:
            kept = Path(tempfile.gettempdir()) / f"{args.project}.log"
            shutil.copy(log_path, kept)
            print(f"App log: {kept}")
        shutil.rmtree(work, ignore_errors=True)
        if args.keep:
            print(f"Kept project {args.project}")
        else:
            status = httpx.delete(proj, headers={"Authorization": f"Bearer {admin_key}"}, timeout=120).status_code
            print(f"Deleted project {args.project}: HTTP {status}")
            if status not in (204, 404):
                failures.append(f"project deletion returned {status}")

    if failures:
        print(f"\nFAIL ({len(failures)}):\n  " + "\n  ".join(failures))
        return 1
    print("\nPASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
