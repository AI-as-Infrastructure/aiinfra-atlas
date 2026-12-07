# Tasks

Sections 1 and 2 are on the prod server and need no code. Section 3 is code.
`add-in-text-citations` resumes only after section 4 passes.

## 1. Preserve what exists

- [ ] 1.1 Last good backups found 2026-12-07 in `~/data_backup/phoenix/` on
      prod (`PHOENIX_BACKUP_DIR=./data_backup` resolves against `$HOME`):
      **2026-11-28** for both projects. `Hansard-Interrating`: 600 spans, all
      100 manifest qa_ids with generation-response and references spans and
      non-empty citations. `Hansard-Prod`: 2516 spans. Runs from 2026-11-29 on
      write empty folders ("Received non-multipart response"). Remaining: copy
      `2026/11/28/` and `~/seed_pool_2026-10-29.json` somewhere no rotation
      removes, and confirm the USB copy holds the same
- [x] 1.2 *Not needed (operator, 2026-12-07):* the 2026-11-28 backups hold the
      data; no Arize export requested
- [x] 1.3 *Operator's assessment (2026-12-07):* no amendment needed — moving
      study data off an external service onto project infrastructure tightens
      the ethics position rather than loosening it
- [x] 1.4 Nightly `make backup-prod` cron commented out on prod 2026-12-07
      (marked `PAUSED`; prior crontab saved to
      `~/crontab.before-phoenix-pause.20261207`). Neither backup job deletes
      old folders, so the 11-28 backups were not at risk; the pause stops empty
      runs and the key echo (1.5). The 02:30 USB copy still runs

- [ ] 1.5 The backup log prints the Phoenix API key in plain text: OTEL rejects
      `PHOENIX_CLIENT_HEADERS` because `Bearer <key>` is not URL-encoded, and
      its error echoes the header. The Phoenix Cloud key is dead, but clear the
      key from `~/phoenix_backup.log` (and the USB copy), and fix the encoding
      in 3.2 before the new key exists

## 2. Install the server (prod, no code)

`sudo` on prod needs a password, so the systemd steps (2.3–2.4, 3.6 deploy)
are run by the operator.


- [x] 2.1 Headroom (2026-12-07, `think-station`): 12 cores, 62 GiB RAM with
      29 GiB available under full load (18 gunicorn processes at ~2.5 GB each),
      8 GiB swap unused, 1.1 TB free disk. Ample
- [x] 2.2 Confirmed from the installed `arize-phoenix==12.9.0` (`phoenix/config.py`):
      `PHOENIX_HOST`, `PHOENIX_PORT`, `PHOENIX_WORKING_DIR` (database
      `<dir>/phoenix.db`), `PHOENIX_ENABLE_AUTH`, `PHOENIX_SECRET` (≥32 chars,
      a digit and a lowercase letter). Roles: ADMIN, MEMBER, VIEWER. gRPC binds
      `[::]:4317` regardless of host; disabled only in read-only mode, so the
      unit confines it with `IPAddressDeny`. Prod has UFW on (inbound DROP),
      systemd 255, cgroup v2
- [ ] 2.3 Run `deploy/phoenix_service.sh` via `make cf` (needs sudo): creates
      `/var/lib/atlas-phoenix` (owner `jamessmithies`, mode 700) and
      `/etc/atlas/phoenix.env` (generated secret, root-only)
- [ ] 2.4 Same script writes and starts `phoenix.service` and waits for it to
      answer. Note `make cf` also restarts gunicorn, which now requires
      Phoenix and a valid key, so do 2.6 then 4.1 before relying on the app
- [ ] 2.5 Confirm `curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:6006/`
      answers on the host, and that neither 6006 nor 4317 answers from another
      machine on the network
- [ ] 2.6 Open the UI by `ssh -L 6006:127.0.0.1:6006 -p 2223 localhost`, sign
      in as admin, change the default admin password, create a system API key
      for ATLAS
- [ ] 2.7 Cloudflare tunnel: add public hostname `phoenix.dhass.org` →
      `http://127.0.0.1:6006` on the existing tunnel
- [ ] 2.8 Cloudflare Access: a self-hosted application for exactly
      `phoenix.dhass.org`, policy *Allow* on the two named email addresses
      (operator, Glen Bernan) only — no domain or group rules. Create it
      **before** 2.7 takes traffic, or in the same sitting
- [ ] 2.9 Verify coverage: `curl -s -o /dev/null -w '%{http_code}'
      https://phoenix.dhass.org/.well-known/cloudflare-access-protected-resource/`
      returns `200`; from a browser not signed in, Access asks for login on `/`
      and on `/v1/projects`
- [ ] 2.10 Phoenix accounts: operator as Admin; Glen Bernan as Viewer. Confirm
      as Viewer that annotations are visible and that delete and API-key
      controls are absent

## 3. Code and configuration

- [x] 3.1 Remove the `https://app.phoenix.arize.com` defaults from
      `backend/services/annotations_cache.py` and `backend/telemetry/feedback.py`;
      an unset `PHOENIX_COLLECTOR_ENDPOINT` fails at startup. Shared
      `backend/services/phoenix_endpoint.py`; `phoenix_client.py`'s bare
      `Client()` fallback removed too
- [x] 3.2 `backend/telemetry/core.py`: drop the Phoenix Cloud comments, and
      URL-encode header values when setting `OTEL_EXPORTER_OTLP_HEADERS`
      (`Bearer%20<key>`), so the key is accepted and never echoed into logs (1.5).
      Headers now built from `PHOENIX_API_KEY`; `PHOENIX_CLIENT_HEADERS` and
      `OTEL_EXPORTER_OTLP_HEADERS` dropped from config, template and the
      staging script (which also printed the key)
- [x] 3.3 `utils/scripts/phoenix_backup_prod.py`: read
      `PHOENIX_COLLECTOR_ENDPOINT`; remove `PHOENIX_SPACE_ID` and
      `PHOENIX_BASE_URL`; fail if unset
- [x] 3.4 `utils/scripts/seed_reset.py` needs no code change (it already reads
      `PHOENIX_COLLECTOR_ENDPOINT` and has no Phoenix Cloud handling); its
      production `--force` guard stays. Verified by 4.6
- [x] 3.5 Add a nightly online SQLite backup of the Phoenix database to the
      backup job, before the API export, into the same dated folder.
      `PHOENIX_DB_PATH`; integrity-checked; missing file fails the run
- [x] 3.6 `deploy/cloudflare/cloudflare.sh` and `deploy/production/production.sh`:
      write `phoenix.service`; `gunicorn` and `llm-worker` gain `After=` and
      `Requires=phoenix.service`. Shared `deploy/phoenix_service.sh`, sourced by both
- [x] 3.7 `config/.env.template`: local endpoint, system-key placeholders, no
      space settings; a `make phoenix` target for development
- [x] 3.8 Tests: endpoint-unset fails fast; backup client uses the collector
      endpoint; no `app.phoenix.arize.com` remains in code
      (`git grep app.phoenix.arize.com -- backend utils config deploy`).
      `tests/backend/modules/test_phoenix_self_hosted.py`, 12 tests, including
      the strict-parser failure the encoding prevents. Suite: 174 passed, the
      same 12 known failures
- [x] 3.9 Docs: `telemetry.md`, `backups.md`, `configuration.md`,
      `production.md`, `inter_rater.md` (reset procedure, Phoenix UI access),
      `.claude/CLAUDE.md` (Phoenix section), `ReadMe.md`. Main section:
      `docs/telemetry.md#self-hosted-phoenix`
- [ ] 3.10 `openspec validate update-phoenix-self-hosted --strict` — not run:
      the `openspec` CLI is not installed on the dev machine

## 4. Deploy and verify (prod)

- [ ] 4.1 Update the server's `.env.production` in place:
      `PHOENIX_COLLECTOR_ENDPOINT=http://127.0.0.1:6006`, the new key in
      `PHOENIX_API_KEY`, `PHOENIX_DB_PATH=/var/lib/atlas-phoenix/phoenix.db`;
      delete `PHOENIX_SPACE_ID`, `PHOENIX_CLIENT_HEADERS` and
      `OTEL_EXPORTER_OTLP_HEADERS`
- [ ] 4.2 `git pull`, `make cf`; confirm all services start in order
- [ ] 4.3 Ask one question in the browser; confirm the trace appears in the
      local Phoenix project with its references span
- [ ] 4.4 Submit one piece of baseline feedback; confirm the annotation lands on
      the span
- [ ] 4.5 Run the backup job by hand; confirm the database file and the parquet
      export are written and readable. Re-enable the cron (1.4)
- [ ] 4.6 `make seed-reset` against a throwaway project to confirm deletion
      works with the system key

## 5. Hand back to `add-in-text-citations`

- [ ] 5.1 In `add-in-text-citations`, replace task 3.1 (delete in the Phoenix
      Cloud UI) with `make seed-reset`; the v0.4.0 project no longer exists, so
      only `rm -f data/seed_pool.json` is needed before the first seed
- [ ] 5.2 Task 3.0 can no longer read the live v0.4.0 pool. Give
      `pool_citation_snapshot.py` a `--from-backup <dir>` source that builds the
      same snapshot from the last good parquet export and the v0.4.0 manifest
      backup (`~/seed_pool_2026-10-29.json`). If the backup lacks references
      spans (1.1), record that the #79 comparison cannot be made and why
- [ ] 5.3 Record the Phoenix Cloud closure, the date it was found (2026-12-07),
      and the last good backup dates in `release-inter-rater-v0-4-0` section 6,
      so the study record explains why v0.4.0's live data is unavailable
