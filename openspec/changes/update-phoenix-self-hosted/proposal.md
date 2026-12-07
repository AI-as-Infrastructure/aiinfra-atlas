# Self-host Phoenix on the production server

## Why

Phoenix Cloud (`app.phoenix.arize.com`) has closed. On 2026-12-07 every request
to it, authenticated or not, returned 502, and Arize's notice offers migration to
Arize AX instead. ATLAS depends on Phoenix for more than observability. It is
the inter-rater study's database:

- the study pool: seeded prompts, answers and citation lists are Phoenix spans;
- every rating: inter-rater scores, rationales and fault tags are span annotations,
  and the only source of truth for them (`docs/inter_rater.md`);
- the submission gate's duplicate and cap checks, which read those annotations
  and fail closed without them;
- baseline user feedback, nightly backups, and the seed, reset and check scripts.

So with Phoenix Cloud gone, no inter-rater session, seed or check can run, and
the `add-in-text-citations` sequence is blocked from its deploy step onward.

Open-source Phoenix is still maintained, and the `arize-phoenix` package ATLAS
already pins (12.9.0) includes the server. Self-hosting restores the dependency
with the same API, so the backend's REST and client calls need no changes.
It also puts study data on infrastructure the project controls, which suits the
FAIR and CARE commitments better than a third-party cloud. Arize AX was
considered and rejected (see `design.md`).

## What Changes

- Run the Phoenix server on the production host as a systemd service from the
  app's own virtualenv, at the pinned `arize-phoenix` version, with SQLite
  storage in a dedicated data directory.
- Bind it to `127.0.0.1`. The UI and API are reachable from outside only
  through `phoenix.dhass.org`, a Cloudflare tunnel route covered by its own
  Access application whose policy names the people approved to see study data
  (the operator and Glen Bernan). Behind Access, each person has their own
  Phoenix account: the operator as Admin, everyone else as Viewer (read-only).
- Enable Phoenix authentication and give ATLAS a system API key, so the
  existing `Authorization: Bearer` paths work unchanged and project deletion
  (`make seed-reset`) works again without the space-admin workaround.
- `PHOENIX_COLLECTOR_ENDPOINT` points at the local server. Remove the Phoenix
  Cloud "space" concept: no `PHOENIX_SPACE_ID`, no `app.phoenix.arize.com`
  defaults in code. An unset endpoint fails at startup rather than defaulting
  to a dead host.
- **BREAKING (config):** `PHOENIX_SPACE_ID` and `PHOENIX_BASE_URL` are
  removed; the backup script reads `PHOENIX_COLLECTOR_ENDPOINT`.
- Back up the Phoenix database file nightly, alongside the existing API export.
- Historical Phoenix Cloud data is not imported. The last good nightly
  backups, plus any export Arize provides, are the archive.

## Impact

- Affected specs: `phoenix-integration` (rewritten from cloud spaces to a
  self-hosted server)
- Affected code: `backend/services/annotations_cache.py`,
  `backend/telemetry/feedback.py`, `backend/telemetry/core.py` (comments and
  validation only), `utils/scripts/phoenix_backup_prod.py`,
  `utils/scripts/seed_reset.py`, `config/.env.template`,
  `deploy/cloudflare/cloudflare.sh`, `deploy/production/production.sh`
- Affected docs: `docs/telemetry.md`, `docs/backups.md`,
  `docs/configuration.md`, `docs/production.md`, `docs/inter_rater.md`,
  `.claude/CLAUDE.md`
- Operations: a new service and data directory on prod, a new API key, an
  updated `.env.production` on the server, and a first full deploy.
- **Ordering:** this change must land before `add-in-text-citations` section 2.
  Its task 3.0 (snapshot the v0.4.0 pool) can no longer read the live project,
  so it reads the last good backup instead (task 5.2 here).
- **Study record:** study data moves from an external service onto project
  infrastructure. The operator's assessment (task 1.3) is that this tightens
  the ethics position and needs no amendment.
