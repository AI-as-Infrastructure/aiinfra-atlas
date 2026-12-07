# Design — self-hosted Phoenix

## Context

ATLAS talks to Phoenix in three ways:

1. **OTLP trace export** (`backend/telemetry/core.py`): a `BatchSpanProcessor`
   posting to `{PHOENIX_COLLECTOR_ENDPOINT}/v1/traces` with headers from
   `PHOENIX_CLIENT_HEADERS`. Non-blocking: an unreachable Phoenix loses
   telemetry but does not delay answers.
2. **REST calls** with `Authorization: Bearer {PHOENIX_API_KEY}`: annotation
   writes (`/v1/span_annotations?sync=true`), annotation reads
   (`/v1/projects/{project}/span_annotations`), project deletion.
3. **The legacy `phoenix.Client`** (`from phoenix import Client`) for span
   dataframes: the inter-rater pool, seed verification, the checks, backups.

All three take a base URL. Nothing in the request paths is specific to Phoenix
Cloud except the `/s/<space>` prefix, which lives only in configuration, two
hard-coded defaults, and the backup script's URL construction.

Constraints: the dependency freeze for the study (no version bumps); a single
production host that also runs gunicorn, the LLM worker, Redis and the
Cloudflare tunnel; fail-fast, lean RSE practice; user privacy.

## Goals / Non-goals

- Goal: restore every Phoenix-dependent path with the smallest code change and
  no version change.
- Goal: study data stays on project infrastructure and is backed up nightly at
  file level, not only through the API.
- Non-goal: migrating off the legacy `phoenix.Client`. It is deprecated
  upstream (Arize-ai/phoenix#11918) but works at the pinned version; moving to
  `arize-phoenix-client` is a dependency change for after the study.
- Non-goal: importing historical Phoenix Cloud data into the new server.

## Decisions

### 1. Self-host open-source Phoenix, not Arize AX

AX is a different product with a different SDK and data model. Moving to it
means rewriting the annotation, pool and backup paths during a dependency
freeze, weeks before a study, and depending on a vendor whose last hosted
offering just closed. Self-hosting changes configuration, not code paths, and
puts study data under project control.

### 2. Run the server from the app's virtualenv, under systemd

`.venv/bin/phoenix serve`, from the same pinned `arize-phoenix==12.9.0` the
backend imports. Server and client then always match, and there is no new
packaging. Docker was rejected: the deploy stack has none, and an image tag is
a second version to keep in step.

`gunicorn.service` and `llm-worker.service` gain `After=` and `Requires=` on
`phoenix.service`. Inter-rating and feedback fail closed without Phoenix by
design, so starting the app without it would only defer the failure.

### 3. SQLite in a dedicated data directory

`PHOENIX_WORKING_DIR=/var/lib/atlas-phoenix`, owned by the service user. The
scale is small: hundreds of prompts, thousands of spans, 400 study ratings.
Phoenix serialises writes through one process, so concurrent gunicorn workers
are not a SQLite concern. PostgreSQL was rejected as a second database service
to run, secure and back up, for no need at this scale.

### 4. Bound to localhost; UI for named people through Cloudflare Access

Phoenix binds `127.0.0.1:6006`. ATLAS reaches it there directly.

People without shell access on the host need the UI to explore study data, so
it is published at `phoenix.dhass.org` through the existing Cloudflare tunnel,
with two independent gates:

1. **Cloudflare Access application for that exact hostname.** The policy lists
   named email addresses, not a domain or group: the operator and Glen Bernan.
   It covers every path, so the REST API is no more exposed than the UI. The
   addresses live in the Cloudflare dashboard, not in the repository.
2. **A Phoenix account per person.** The operator is Admin. Everyone else is
   Viewer: they can read traces, ratings and annotations but cannot change or
   delete data or create API keys.

Who is on the list is an ethics question, not a technical one: only people the
study's approval permits to see participant data. Adding someone means adding
them in both places.

Coverage is verified with the check `cloudflare-deployment` already specifies
for tunnel routes (`/.well-known/cloudflare-access-protected-resource/` returns
`200`), not by whether an unauthenticated request redirects. A route without
its Access application is a misconfiguration, as for SSH routes.

There is no SSH fallback for the UI: prod's sshd sets `AllowTcpForwarding no`,
a hardening choice this change leaves alone. With Cloudflare down, the REST API
is still usable from a shell on the host.

`IPAddressDeny=any` with `IPAddressAllow=localhost` on the unit still holds:
`cloudflared` connects from the same host. It also confines Phoenix's gRPC
receiver, which binds every interface whatever `PHOENIX_HOST` says and cannot
be disabled without making the server read-only. UFW's inbound DROP is a
second layer.

Rejected: no public route at all (excludes collaborators without shell access);
shell accounts for collaborators (far more privilege than reading data);
sharing only parquet exports (right for post-study analysis, but no live view
during the study). Phoenix's own OAuth2 could replace the second login later;
not needed for two people.

### 5. Authentication on, with a system API key

Authentication is enabled even on localhost, with a generated secret. That
protects against any other local process or a mistaken future route, and keeps
the existing Bearer code paths exercised exactly as before. The app uses a
system key, which can delete projects, so `make seed-reset` works again and the
v0.4.0 Task 4.1 workaround (delete in the UI as a space admin, then 404-check)
is no longer needed.

`PHOENIX_API_KEY` becomes the only credential. `PHOENIX_CLIENT_HEADERS` and
`OTEL_EXPORTER_OTLP_HEADERS` are dropped from configuration: the exporter's
header is built from the key and URL-encoded. Found while implementing: on
prod the unencoded `Authorization=Bearer <key>` was rejected by
OpenTelemetry's strict parser, so traces were exported with no auth header,
and the parser's warning printed the key into `~/phoenix_backup.log`. The
Phoenix package parses `PHOENIX_CLIENT_HEADERS` itself in every process, and
already adds `Authorization` from `PHOENIX_API_KEY` when that variable is unset.

### 6. Configuration: one endpoint, no spaces

`PHOENIX_COLLECTOR_ENDPOINT=http://127.0.0.1:6006` is the only location setting.
`PHOENIX_SPACE_ID` and `PHOENIX_BASE_URL` are removed, and the backup script
reads `PHOENIX_COLLECTOR_ENDPOINT`. The two hard-coded
`https://app.phoenix.arize.com` defaults (`annotations_cache.py`, `feedback.py`)
are removed: a missing endpoint is a startup error, not a silent fallback to a
closed service.

### 7. Backups: database file plus API export

Nightly, before the existing API export: an online SQLite backup
(`sqlite3 <db> ".backup <dest>"`) into the dated backup folder, copied to USB
with the rest. A file backup restores the server exactly, including state the
API export flattens. The API export (parquet, annotations merged) stays as the
analysis input.

### 8. Historical data is archived, not imported

The v0.4.0 pool is being discarded anyway (`add-in-text-citations`), and no
participant has rated. What remains in Phoenix Cloud is pilot data and
Hansard-Prod organic feedback. The last good nightly parquet backups, and any
export Arize supplies, are the archive. Re-importing would mean rebuilding
spans from dataframes and re-attaching annotations, for no analytic gain.

## Risks / Trade-offs

- **Single host holds app and data.** A disk loss takes both. Mitigated by the
  nightly file backup and USB copy; recovery means restoring the database file
  and restarting the service.
- **Server resources.** Phoenix adds a process and a database to a host that
  runs the LLM worker. Check memory and disk headroom before installing (task 2.1).
- **Server settings.** Confirmed from the installed 12.9.0 package (task 2.2):
  `PHOENIX_HOST`, `PHOENIX_PORT`, `PHOENIX_WORKING_DIR` (database at
  `<dir>/phoenix.db`), `PHOENIX_ENABLE_AUTH`, `PHOENIX_SECRET` (at least 32
  characters with a digit and a lowercase letter). The gRPC receiver binds
  `[::]` regardless of `PHOENIX_HOST` and is disabled only in read-only mode,
  hence `IPAddressDeny` on the unit (decision 4).
- **Upstream deprecation.** The legacy client remains a debt; recorded for
  after the study.

## Migration plan

1. Archive what exists (section 1): last good backups, an Arize export request.
2. Install and verify the server locally on prod (section 2).
3. Land the code and config changes (section 3), deploy, verify end to end (section 4).
4. Resume `add-in-text-citations` from its section 2, with task 3.0 reading the
   backup (section 5).

Rollback: there is no Phoenix Cloud to roll back to. A failed install leaves the
app as it is now — up, with telemetry and inter-rating unavailable.
