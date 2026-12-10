# Tasks

Sections 1 and 2 are on the prod server and need no code. Section 3 is code.
`add-in-text-citations` resumes only after section 4 passes.

## 1. Preserve what exists

- [x] 1.1 Last good backups found 2026-12-07 in `~/data_backup/phoenix/` on
      prod (`PHOENIX_BACKUP_DIR=./data_backup` resolves against `$HOME`):
      **2026-11-28** for both projects. `Hansard-Interrating`: 600 spans, all
      100 manifest qa_ids with generation-response and references spans and
      non-empty citations. `Hansard-Prod`: 2516 spans. Runs from 2026-11-29 on
      write empty folders ("Received non-multipart response"). Remaining: copy
      `2026/11/28/` and `~/seed_pool_2026-10-29.json` somewhere no rotation
      removes, and confirm the USB copy holds the same
      *Done 2026-12-08:* USB copy of `2026/11/28/` matches by sha256. Pinned
      copy, with `pool_v0.4.0_citations.json` and a `SHA256SUMS`, at
      `~/data_backup/phoenix-pinned-v0.4.0/` (mode 700, outside the job's
      source folder) and `/mnt/usb/atlas-phoenix-pinned-v0.4.0/` (verified)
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

- [x] 1.5 The backup log prints the Phoenix API key in plain text: OTEL rejects
      `PHOENIX_CLIENT_HEADERS` because `Bearer <key>` is not URL-encoded, and
      its error echoes the header. The Phoenix Cloud key is dead, but clear the
      key from `~/phoenix_backup.log` (and the USB copy), and fix the encoding
      in 3.2 before the new key exists
      *Done 2026-12-07:* 207 occurrences redacted in `~/phoenix_backup.log`;
      no other log holds it; the USB job copies only `~/data_backup/phoenix`, and
      a search of `/mnt/usb` found no key. The new code no longer sets the header
      that caused it (3.2), and the manual backup run (4.5) echoed nothing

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
- [x] 2.3 Run `deploy/phoenix_service.sh` via `make cf` (needs sudo): creates
      `/var/lib/atlas-phoenix` (owner `jamessmithies`, mode 700) and
      `/etc/atlas/phoenix.env` (generated secret, root-only)
      *Done 2026-12-07* via `make cf`
- [x] 2.4 Same script writes and starts `phoenix.service` and waits for it to
      answer. Note `make cf` also restarts gunicorn, which now requires
      Phoenix and a valid key, so do 2.6 then 4.1 before relying on the app
      *Done 2026-12-07.* `systemctl show phoenix`: `IPAddressAllow=127.0.0.0/8 ::1/128`,
      `IPAddressDeny=0.0.0.0/0 ::/0`, `User=jamessmithies`
- [x] 2.5 Confirm `curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:6006/`
      answers on the host, and that neither 6006 nor 4317 answers from another
      machine on the network
      *Done 2026-12-07:* HTTP 200 on 127.0.0.1:6006; 6006 bound to loopback;
      4317 bound to `*` but a connection to it through the LAN address
      (192.168.0.101), even from the host itself, is blocked by the unit
- [x] 2.6 Sign in as admin, change the default admin password
      (`admin@localhost` / `admin` in 12.9.0, flagged for reset), create a system
      API key for ATLAS. *System key created and installed 2026-12-07 (4.1).*
      Not by SSH port-forward: prod's sshd has `AllowTcpForwarding no`. Through
      `phoenix.dhass.org` (2.7–2.9)
      *Admin password changed by the operator 2026-12-07*
- [x] 2.7 Cloudflare tunnel: add public hostname `phoenix.dhass.org` →
      `http://127.0.0.1:6006` on the existing tunnel
      *Done 2026-12-07*
- [x] 2.8 Cloudflare Access: a self-hosted application for exactly
      `phoenix.dhass.org`, policy *Allow* on the two named email addresses
      (operator, Glen Bernan) only — no domain or group rules. Create it
      **before** 2.7 takes traffic, or in the same sitting
      *Done 2026-12-07.* The route went live first with the Allow policy not
      attached to an application for this hostname: for a short time the
      Phoenix login page was public (check returned `404`, `/` served Phoenix
      directly). Phoenix then held one test answer and the admin password had
      been changed. Fixed by adding a self-hosted application for exactly
      `phoenix.dhass.org` in the `d-hass` team, as for `atlas-hansard.dhass.org`
- [x] 2.9 Verify coverage: `curl -s -o /dev/null -w '%{http_code}'
      https://phoenix.dhass.org/.well-known/cloudflare-access-protected-resource/`
      returns `200`; from a browser not signed in, Access asks for login on `/`
      and on `/v1/projects`
      *Done 2026-12-07:* protection check `200`; `/`, `/v1/projects` and
      `/v1/span_annotations` all `302` to `d-hass.cloudflareaccess.com` when
      unauthenticated
- [x] 2.10 Phoenix accounts: operator as Admin; Glen Bernan as Viewer. Confirm
      as Viewer that annotations are visible and that delete and API-key
      controls are absent
      *2026-12-08:* Glen Bernan added as Viewer; operator uses `admin@localhost`
      as Admin. Viewer check still to do
      *2026-12-10: handed to Glen Bernan (study lead), who now holds Phoenix
      and Cloudflare Access; not verified here*
- [x] 2.11 Before the focus groups: add the focus group testers' email
      addresses to the Cloudflare Access *Allow* policy for the ATLAS app
      (`atlas-hansard.dhass.org`), not to `phoenix.dhass.org`, which stays
      limited to the operator and Glen Bernan (2.8)
      *2026-12-10: handed to Glen Bernan, who has Cloudflare Access and runs
      the focus groups from here*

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
- [x] 3.10 `openspec validate update-phoenix-self-hosted --strict`
      *Done 2026-12-08* via `npx @fission-ai/openspec`. It rejected the two
      MODIFIED requirements for dropping their Space scenarios; they are now
      REMOVED and re-ADDED as "Phoenix API Calls to the Configured Endpoint"
      and "Fail-Closed Phoenix Configuration Errors". Valid

## 4. Deploy and verify (prod)

- [x] 4.1 Update the server's `.env.production` in place:
      `PHOENIX_COLLECTOR_ENDPOINT=http://127.0.0.1:6006`, the new key in
      `PHOENIX_API_KEY`, `PHOENIX_DB_PATH=/var/lib/atlas-phoenix/phoenix.db`;
      delete `PHOENIX_SPACE_ID`, `PHOENIX_CLIENT_HEADERS` and
      `OTEL_EXPORTER_OTLP_HEADERS`
      *Done 2026-12-07:* Phoenix lines edited by Claude (prior file at
      `~/env.production.before-phoenix-selfhost.20261207-1008`); key added by
      the operator. Variable-name diff against the prior file shows only the
      intended changes
- [x] 4.2 `git pull`, `make cf`; confirm all services start in order
      *Done 2026-12-07:* all three services active; `/api/health` 200; no
      errors or header warnings in the log since the restart
- [x] 4.3 Ask one question in the browser; confirm the trace appears in the
      local Phoenix project with its references span
      *Done 2026-12-07* with a request to `/api/ask/stream` on the host: 6
      spans in `Hansard-Interrating` (the same six span types as the seeded
      pool), 20 citations on the references span, 6 in-text `[n]` in the answer,
      `atlas_version` on the pipeline span. The test span remains in the project
      until the reseed's reset
- [x] 4.4 Submit one piece of baseline feedback; confirm the annotation lands on
      the span *Covered by `add-in-text-citations` 3.4, 2026-12-10*
- [x] 4.5 Run the backup job by hand; confirm the database file and the parquet
      export are written and readable. Re-enable the cron (1.4)
      *Done 2026-12-07:* `make backup-prod` wrote `phoenix.db` (integrity ok)
      and the parquet export; no key in the output. Cron re-enabled. The copy
      was written world-readable (home is 750, sole account, so not exposed);
      the script now writes it 600, and today's copy was chmod 600 by hand
- [x] 4.6 `make seed-reset` against a throwaway project to confirm deletion
      works with the system key
      *Failed 2026-12-08:* `ATLAS-SeedTest` created (200), then
      `DELETE /v1/projects/ATLAS-SeedTest` → 403 "Only admin or system users
      can perform this action". In 12.9.0 a system API key authenticates as a
      `PhoenixUser` with role `SYSTEM`, and `is_admin` is true only for
      `ADMIN` (`phoenix/server/bearer_auth.py`); only `PHOENIX_ADMIN_SECRET`
      yields `PhoenixSystemUser`. Creating projects and writing spans work.
      Blocks `add-in-text-citations` 3.1 until resolved. `ATLAS-SeedTest` kept
      for 4.7
      *Fix 2026-12-08:* `seed_reset.py` now requires `PHOENIX_ADMIN_API_KEY`,
      an Admin user's key (created by the operator as `admin@localhost`), and
      no longer uses the system key. Template, `telemetry.md` and
      `inter_rater.md` updated; test for the missing key. Suite: 179 passed,
      the same 12 known failures. Retest on prod once the key is in
      `.env.production`
      *Passed 2026-12-08:* with the Admin user key (`ApiKey:3`, owner `admin`,
      role ADMIN) `seed_reset.py` deleted `ATLAS-SeedTest` and removed only its
      throwaway manifest. The interim "Seed reset" system key was deleted.
      Unblocks `add-in-text-citations` 3.1
- [x] 4.7 **Load test ATLAS → Phoenix.** `make rater-load` stubs Phoenix
      (it proves the Redis gate, not the write path), and Phoenix Cloud's
      capacity no longer applies. Against a throwaway project on the local
      server: concurrent answers (traces) plus a burst of annotation writes at
      the study's peak — 20 reviewers submitting at once, ~6 annotations per
      rating across 16 gunicorn workers. Expect no lost or duplicated
      annotations, no write errors, and acceptable latency; watch SQLite write
      contention and Phoenix memory. Needs a small load script; none exists
      *Script 2026-12-08:* `make phoenix-load`
      (`utils/scripts/phoenix_load_test.py`, `docs/load_testing.md`). Passed
      against a local server at small scale (10 answers, 4 reviewers: 240/240
      annotations, no duplicates, no errors).
      *Prod run 2026-12-07 22:28 UTC: PASS.* 100 answers queryable after
      12.7s; 400 ratings (2400 annotations) from 20 reviewers at once in 9.1s
      (43.8 ratings/s), latency p50 0.23s / p95 0.92s / max 2.63s, 0 errors;
      40 answers sent during the burst queryable after 1.7s; 2400/2400
      annotations, 0 duplicates, every answer 4 distinct ratings. Phoenix
      memory 417 → 463 MB, database 2.7 → 15.5 MB. No errors or lock
      messages in the phoenix journal. Project deleted (204)
- [x] 4.8 Feedback and inter-rating annotations land in Phoenix end to end:
      covered by `add-in-text-citations` 3.4 (feedback) and 3.5 (inter-rating),
      which run against this server. *Both done 2026-12-09/10*

## 5. Hand back to `add-in-text-citations`

- [x] 5.1 In `add-in-text-citations`, replace task 3.1 (delete in the Phoenix
      Cloud UI) with `make seed-reset`; the v0.4.0 project no longer exists, so
      only `rm -f data/seed_pool.json` is needed before the first seed.
      *Done 2026-12-07* (`make seed-reset` clears the test traffic too)
- [x] 5.2 Task 3.0 can no longer read the live v0.4.0 pool. Give
      `pool_citation_snapshot.py` a `--from-backup <dir>` source that builds the
      same snapshot from the last good parquet export and the v0.4.0 manifest
      backup (`~/seed_pool_2026-10-29.json`). If the backup lacks references
      spans (1.1), record that the #79 comparison cannot be made and why.
      *Done 2026-12-07:* `snapshot --from-backup PARQUET --manifest JSON`; run
      on prod, 100 prompts (see `add-in-text-citations` 3.0). Found while
      building it: stored citations keep the full passage in `full_content`;
      `text` is a ~300-character excerpt. Both scripts now use the full passage
      (the quotation check would otherwise have failed correct quotes)
- [x] 5.3 Record the Phoenix Cloud closure, the date it was found (2026-12-07),
      and the last good backup dates in `release-inter-rater-v0-4-0` section 6,
      so the study record explains why v0.4.0's live data is unavailable.
      *Done 2026-12-07* (recorded before section 1, where it reads first)
