# Tasks

All steps are manual. Order matters — see the constraints in `proposal.md`.
Everything up to task 5.1 is reversible; from 5.1 onward you are publishing a
citable artifact.

## Verified 2026-08-28

Ticked above from direct evidence, not inspection:

- Config and Redis confirmed by `utils/scripts/inter_rater_preflight.py` run on
  the prod server: 100-prompt manifest, `20 x 20 = 100 x 4` balanced, 100 of 100
  spans indexed, cohort slots readable from Redis.
- Two reviewers each offered 20 prompts with non-identical queues (overlap 4,
  design predicts ~3.2). A shared *first* prompt is expected: the lowest-sorted
  span goes to `max_ratings` slots and leads each of their queues.
- Both reviewers' ratings confirmed in the Phoenix export as
  `[inter-rating-1]` / `[inter-rating-2]` on the original span, carrying all six
  scales, per-scale rationales, faults and fault rationale. Rationales appear
  only against extreme scores, as the form requires.
- `atlas_version = "Hansard 0.4.0"` on all 100 seeded spans.
- Anonymisation: the whole export contains no email addresses and exactly two
  `anon_` identifiers.
- `PHOENIX_PROJECT_BACKUPS` includes `Hansard-Interrating`; nightly export runs
  01:20, USB copy 02:30.

Still open in sections 2-3, for the manual tester: **Task 2.4** (`make seed-dry`).
Tasks 3.5 and 3.6 were closed out on 2026-09-17.

Two reviewer cohort slots are already spent by pilot logins. Section 4's re-seed
clears them — new `qa_ids` give a new pool fingerprint and a fresh cohort of 20.

Post-deployment sequence for section 5 now lives in
`openspec/specs/post-deployment/spec.md` (`add-post-deployment-spec`, archived
2026-08-28).

## Verified 2026-09-17

- **Task 2.1** done: `git pull` then `make cf` on the prod server, deploying
  `f8ac90b`. The frontend was rebuilt, so reviewers get the current rubric UI.
  This is the commit the `v0.4.0` tag should name unless something further is
  deployed before the session.
- Citation hover cards checked in the browser and behaving. `f8ac90b` fixed four
  defects in the `#71` placement code, in both `ChatHistory.vue` and
  `InterRaterPlayback.vue`: the card stuck open when the pointer left the
  citation, flickered out from under the pointer when moved across it, was
  measured wearing the previous card's box, and could float to the top of the
  window detached from its citation. This is the browser evidence #71 needs
  before §6.7 of `update-inter-rater-reviewer-ux` closes it.
- Section 3 closed out: the per-prompt cap under real use (3.5), `make rater-load`
  on the server (3.5a), duplicate submission refused (3.6), two-reviewer
  attribution via `make rater-check` (3.6a), and the tester walkthrough of
  Part 2 of `docs/inter_rater_manual_testing.md` (3.6b). Confirmed by the
  developer; the pilot is complete and section 4's re-seed is now the next step.

## Schedule revised 2026-09-17

The session was to run in the second half of September. It is now **probably late
October 2026**, not yet booked. The repo is prepared after a period of leave, with
a further week of manual testing before release.

Revised ordering, which matters because section 4 is a one-way door:

1. Leave, then a week of manual testing **against the existing pilot pool** — do
   not seed early to test on fresh data.
2. Section 4 re-seed immediately before the session, not before the testing week.
3. Section 5 tag after that. The Task 5.4 candidate moves if anything further is
   deployed during testing; re-check on the server rather than reusing the SHA
   recorded below.
4. `CITATION.cff` still reads `date-released: "2026-08-27"`. It must carry the
   real publication date (Task 5.3).
5. The dependency freeze extends to the new date, so #78 and the Dependabot
   backlog stay deferred accordingly.

### Vector-store date defect retained deliberately

Issue #79: 481 of 94,800 chunks carry dates scraped from quoted text rather than
the sitting date — 277 from a 1 August 1901 sitting labelled
`Wellington, 14th October, 1895`, and 204 labelled `1501`, both from OCR damage in
the source filenames defeating `extract_date_from_filename`.

The extra weeks would have allowed a fix. **The operator has decided not to fix
it**, and to retain it as a *known-defect control* for the study: a reviewer who
reports a citation dated 1895 in an 1901 corpus demonstrates that the feedback
instrument surfaces real data-quality faults. Decided 2026-09-17, before the
session and before any reviewer has seen the data, which is what makes it a
control rather than a retrospective reading of an accident.

Consequences to honour:

- **Do not fix #79 before the session.** A well-meaning cleanup would silently
  remove the control.
- The defect is a genuine data-quality fault in a dataset that will be cited. It
  should be disclosed in the paper whether or not a reviewer catches it — the
  control is about the instrument, not about the dates being acceptable.
- Record it in section 6 (Task 6.7) so the study record carries it.
- Whether it was caught is itself a finding worth reporting, in either direction.

## Phoenix Cloud closed (found 2026-12-07)

Phoenix Cloud (`app.phoenix.arize.com`) shut down between the nightly exports
of 2026-11-28 and 2026-11-29; every request returned 502 when it was found on
2026-12-07. The v0.4.0 `Hansard-Interrating` project, holding the seeded pool
and the pilot ratings, existed only there and is gone. What survives:

- `~/data_backup/phoenix/2026/11/28/` on prod: the last good export. 600 spans
  for `Hansard-Interrating` (all 100 manifest prompts with answers and
  citations, plus pilot annotations merged in) and 2516 for `Hansard-Prod`.
- `~/seed_pool_2026-10-29.json`: the v0.4.0 manifest.
- `~/pool_v0.4.0_citations.json`: the pool's citation lists, built from the
  backup (`add-in-text-citations` 3.0).

No participant had rated, and the v0.4.0 pool was already to be replaced
unrated (`add-in-text-citations`), so no study data was lost. ATLAS now runs
Phoenix itself (`update-phoenix-self-hosted`), released with in-text citations
as v0.5.0.

## 1. Production configuration

- [x] **Task 1.1**: Confirm `config/.env.production` **on the prod server** has
      the values below. The local dev-machine copies of `.env.production`,
      `.env.staging` and `.env.development` were updated on 2026-08-27; the
      server's copy is separate and must be edited there:
      `INTER_RATER_ENABLED=true`, `INTER_RATER_PROJECT=Hansard-Interrating`,
      `PHOENIX_PROJECT_NAME=Hansard-Interrating`,
      `PHOENIX_PROJECT_BACKUPS=Hansard-Prod,Hansard-Interrating`,
      `INTER_RATER_MAX_RATINGS=4`, `INTER_RATER_REVIEWERS=20`,
      `INTER_RATER_SESSIONS_PER_USER=20`, `INTER_RATER_DEFAULT_UI=true`,
      `INTER_RATER_POOL_MANIFEST=data/seed_pool.json`
- [x] **Task 1.2**: Set `ATLAS_VERSION="Hansard 0.4.0"` in
      `config/.env.production` (and staging). Must happen before seeding — it is
      written to every Phoenix span, so it stamps the study data with the code
      version
- [x] **Task 1.3**: Confirm `REDIS_URL` is set and Redis is reachable. The
      submission gate and cohort registry both require it and fail closed
      without it
- [x] **Task 1.4**: Confirm `AUTH_METHOD=cloudflare` (or `cognito`) — inter-rating
      returns an empty session list under `AUTH_METHOD=none`

## 2. Deploy and verify startup

- [x] **Task 2.1**: *(done 2026-09-17 at `f8ac90b`)* `git pull` on the prod
      server, then run the full deploy
      (`make cf` — prod runs behind the Cloudflare tunnel, `AUTH_METHOD=cloudflare`).
      A frontend rebuild *is* required: `INTER_RATER_DEFAULT_UI` is served at
      runtime, but `InterRaterPlayback.vue`, `InterRaterDashboard.vue` and
      `ExtendedFeedback.vue` all changed since v0.3.0, so a bare backend restart
      would leave reviewers on the old rubric UI
- [ ] **Task 2.2**: Confirm the backend starts. It should, with no study pool yet
      present — the missing-manifest check runs at allocation, not startup
- [ ] **Task 2.3**: Load `/inter-rater` as an authenticated user and confirm it
      reports an error about the study pool rather than showing an empty queue.
      An empty queue here means the pool guard is not active
- [ ] **Task 2.4**: `make seed-dry` — confirm the sizing check and that
      `INTER_RATER_PROJECT` matches `PHOENIX_PROJECT_NAME`

## 3. Pilot

Pick one approach. The first needs no settings churn and is preferred.

**Scope note.** This is a one-developer project with one part-time research
assistant, who also runs the focus groups. Human testing time is the scarcest
resource here, so spend it only on what automation cannot reach:

- **Browser rendering** — the ⓘ tooltips and citation cards. #70 was a
  browser-behaviour defect that passed code review, and no test catches it.
- **The completion state** — `completeRun`, the "Thank You!" screen and the
  history button inside it are unreachable below 20/20.
- **General feel** — anything slow, confusing, or easy to get wrong.

Everything else already has cover: `make rater-load` races 400 submissions on
real Redis across independent worker views, `make rater-check` validates the
annotation format and attribution against the live project, and the allocation
design is simulated end to end in `test_inter_rater_allocation_coverage.py`.
Tasks marked *optional* below are ones that coverage already reaches.

- [x] **Task 3.1a**: *Full-pool pilot.* `make seed` (all 100 questions). Confirm
      `data/seed_pool.json` is written with `count: 100` and
      `project: Hansard-Interrating`
- [ ] **Task 3.1b**: *Or short pilot.* Temporarily set `INTER_RATER_MAX_RATINGS=4`,
      `INTER_RATER_REVIEWERS=4`, `INTER_RATER_SESSIONS_PER_USER=5`, restart, then
      `make seed SEED_ARGS="--count 5"`. Restore study values afterwards
- [x] **Task 3.2**: Log in as two distinct reviewers and confirm each is offered a
      queue, and that the two queues are not identical
- [x] **Task 3.3**: Submit a full rating from each account. Confirm all six scales,
      the per-scale rationales, faults and fault rationale are all captured
- [x] **Task 3.4**: In Phoenix, confirm annotations land on the original span
      under `Hansard-Interrating` with `[inter-rating-N]` prefixes, and that
      `atlas_version` on the spans reads `Hansard 0.4.0`
- [x] **Task 3.5**: Confirm no prompt exceeds `INTER_RATER_MAX_RATINGS` ratings.
      `make rater-load` now covers the coordination for this — 400 submissions
      racing on real Redis with 8 independent worker views — but it stubs
      Phoenix, so it proves the gate never *decides* to overfill, not that the
      write path agrees. This remains the end-to-end check
- [x] **Task 3.5a**: `make rater-load` on the server. Expect 5 passed. Re-run
      after any change to the submission gate or the pool snapshot
- [x] **Task 3.6**: Rate the same prompt twice from one account and confirm the
      second attempt is refused as **already rated**, distinct from a prompt
      someone else filled, and is not written twice
- [x] **Task 3.6a**: With a second reviewer, rate a prompt the first reviewer
      already rated. This is the only way to reach the multi-rater paths — a
      single tester cannot, because the allocator will not re-offer a rated
      prompt. Then `make rater-check` and confirm attribution stays clean:
      every group resolving to exactly one rater, zero collisions
- [x] **Task 3.6b**: Send the tester Part 2 of `docs/inter_rater_manual_testing.md`.
      It is self-contained and now covers the reviewer-facing checks from
      `update-inter-rater-reviewer-ux` §6: ⓘ tooltips on hover, citation cards
      at both ends of the row, Back / reload / FAQ detour, rating history
      mid-run and after completion, the header count, and the wording of a
      duplicate refusal.
      Ask for the **whole list of 20** — the completion state, and the history
      button within it, are unreachable at 19. Allow about an hour. Tell them
      the ratings are test data and will be deleted by `make seed-reset`, so
      they need not hold back
- [ ] **Task 3.6c** *(optional — already covered)*: Deliberately arranging
      multi-rater cover. Two spans in `Hansard-Interrating` already carry two
      ratings from different raters, and `make rater-check` reports every group
      attributable with zero collisions, so the `[inter-rating-N]` join is
      validated against real data. Arranging a third example is not worth a
      solo dev's time.
      If you do want it: both testers sign in *before* either rates (signing in
      fixes the queue), then `make rater-check` names the prompts the pair
      shares — quote one to the second tester. The pre-flight says plainly when
      a pair shares nothing, which on this design happens for about 4% of pairs.

## 4. Seed the study pool

Done 2026-10-30 (AEDT) on prod at `021f4d8`, after confirming
`sha256sum data/seed_questions.json` = `611f29c4…d2d9b3` (v2 prompt set).

- [x] **Task 4.1**: `make seed-reset` — deletes the Phoenix project and the study
      pool manifest. Verify the project name it prints before confirming.
      *On prod this cannot work as written.* `ENVIRONMENT=production` makes it
      refuse without `SEED_ARGS="--force"`, and the prod API key is a user-level
      key, so Phoenix Cloud answers the DELETE with 403 — whether or not the
      project exists, since the role check comes first. Delete the project in
      the Phoenix UI as a space admin, confirm it is gone with a GET on
      `/v1/projects/<name>` (expect 404), then `rm -f data/seed_pool.json`,
      which the script only removes after a successful delete
- [x] **Task 4.2**: `make seed` (all 100 questions). Phoenix verification
      100/100 LLM spans, 100/100 references spans
- [x] **Task 4.3**: Confirm `data/seed_pool.json` has `count: 100`, and back it
      up alongside the Phoenix export. It defines the pool for reproducibility
      and is gitignored. `count: 100`, `created: 2026-10-29T22:31:33Z`; copied
      to `~/seed_pool_2026-10-29.json` on prod
- [x] **Task 4.4**: Log in as one reviewer and confirm a 20-prompt queue is
      offered with no errors. *Done on a test seed, then re-seeded.* Any
      signed-in page load claims a permanent cohort slot (the header fetches
      `/api/inter-rater/stats`, which allocates), and the design has no spare
      slots, so a login against the final pool would lock out the 20th
      participant. The developer seeded, logged in (20 prompts, no delay),
      rated one prompt and found it in Phoenix, then deleted the project and
      seeded the final pool. The final pool is verified by 4.4a, which reads
      Redis without claiming a slot. Only participants sign in from here on
- [x] **Task 4.4a**: `make rater-check`. The pre-flight must report the design
      saturated — the capacity equation is exact, and a pool that misses it now
      blocks submissions as well as allocation. The annotation check must report
      every name recognised. Do this before reviewers arrive, not after.
      BALANCED (100 × 4 = 400 = 20 × 20), 100 of 100 seeded spans in Phoenix,
      cohort slots 0 of 20, no annotations, OK
- [x] **Task 4.5**: Do not seed again after this point. Re-seeding changes the
      cohort fingerprint and reassigns every reviewer slot
      *Superseded by `add-in-text-citations`: the pool is reseeded with the
      in-text citation prompt before any participant rates, and released as v0.5.0.*

## 5. Tag and release

- [x] **Task 5.1**: Push `main` to origin — done, `origin/main` == `main` at `7c0bcb5`
- [x] **Task 5.2**: If a DOI is wanted, confirm the GitHub–Zenodo integration is
      active *before* publishing. Zenodo only archives releases created after its
      webhook exists; v0.3.0 has no recorded DOI, so verify rather than assume.
      Webhook active (release events). v0.3.0 did get a DOI,
      `10.5281/zenodo.20174214`, now recorded in `ReadMe.md`
- [x] **Task 5.3**: Add `version: 0.4.0` and `date-released:` to `CITATION.cff`,
      plus ORCIDs for both authors, and confirm the author list is complete.
      `date-released: 2026-10-30`; identifier is the concept DOI
      `10.5281/zenodo.17204351`. Zenodo records the publication date as
      2026-10-29, because GitHub published at 22:40 UTC
- [x] **Task 5.4**: *(done 2026-10-30: `v0.4.0` → `021f4d8`, the commit prod
      ran when the pool was seeded)* Tag `v0.4.0` on the exact commit deployed to prod and verified
      in the pilot. Candidate as of 2026-09-17: **`f8ac90b`** — deployed to prod
      that day via `make cf`, and the tip of `main` at the time. (The earlier
      2026-08-27 candidate `f12b322` is superseded.) Ticking tasks in this file
      moves the branch tip past the deployed commit, so tag the deployed SHA
      explicitly rather than `main`, or redeploy first so tree and tag agree.
      Confirm with `git log --oneline -1` on the server. If further commits land
      during testing, the candidate moves — tag what was actually deployed and
      verified, not the branch tip.

      **Superseded 2026-10-30: `f8ac90b` is no longer the target.** It carries
      the May seed questions. The v2 prompt set (`6b2f27c`, with the P031
      wording fix in `e91db56`) only exists from `e91db56` onward, so a tag on
      `f8ac90b` would not contain the prompts actually seeded. Tag the commit
      prod is on when section 4 runs — at least `e91db56`. Before seeding,
      `git pull` on the server and confirm `sha256sum data/seed_questions.json`
      reads `611f29c4968a9c9466c17af8572314bf956cd210bcecf45153a7ddff7dd2d9b3`
      (Glen's set as reviewed, plus the P031 fix). `seed_questions.json` is
      read by `make seed` from disk, so a `git pull` is enough; application
      code is unchanged since `f8ac90b`, so no `make cf` is needed:

      ```bash
      git tag -a v0.4.0 <verified-sha> -m "v0.4.0 - inter-rater study integrity"
      git push origin v0.4.0
      ```
- [x] **Task 5.5**: Publish the GitHub release using `docs/releases/v0.4.0.md`,
      removing its DRAFT banner. Published 2026-10-29T22:40Z, replacing the
      August draft
- [x] **Task 5.6**: Add v0.4.0 to the "Major Releases" list in `ReadMe.md`, with
      its DOI once Zenodo has minted one: `10.5281/zenodo.23783223`

## 6. Record study provenance

Needed for the paper's methods section and for replication. Record before
reviewers begin, because some of it changes afterwards.

- [x] **Task 6.1**: Record the `v0.4.0` commit SHA.
      `021f4d8f3e6497115053e0cf4421069a444671cd`; DOI `10.5281/zenodo.23783223`
- [x] **Task 6.2**: Record the active test target: LLM provider, model name,
      temperature (`TEST_TARGET` and `backend/targets/<target>.txt`).
      `k20_openrouter_claude_sonnet`: OpenRouter, `anthropic/claude-sonnet-4.6`,
      temperature 0.7 (`backend/modules/response.py`), `SEARCH_K=20`,
      `CITATION_LIMIT=20`, `SEARCH_SCORE_THRESHOLD=0.0`
- [x] **Task 6.3**: Record the vector store version and embedding model.
      ChromaDB collection `blert_1000`, multi-corpus, LFS baseline from
      `3aaf1c1` (2025-08-28); embeddings `Livingwithmachines/bert_1890_1900`
- [x] **Task 6.4**: Record the Phoenix project name and the study pool manifest
      (`count`, `created`, and the qa_id list). `Hansard-Interrating`;
      `count: 100`, `created: 2026-10-29T22:31:33Z`. The qa_id list is in the
      manifest backup (`~/seed_pool_2026-10-29.json` on prod), not repeated here
- [x] **Task 6.5**: Record the study design actually configured: pool size,
      `MAX_RATINGS`, `REVIEWERS`, `SESSIONS_PER_USER`, and the resulting ratings
      per prompt. 100 prompts, `MAX_RATINGS=4`, `REVIEWERS=20`,
      `SESSIONS_PER_USER=20`: exactly 4 ratings per prompt, 400 in total.
      Prompts are the v2 set, P001–P100 (`data/seed_questions.json` at `v0.4.0`)
- [x] **Task 6.6**: Record the rubric version — the six scales as shipped, noting
      that superseded fields remain on the model for older data. Corpus
      fidelity, citation quality, relevance, coherence, uncertainty, historical
      contextualisation; rationales required for extreme scores, plus a global
      fault rationale. Superseded fields remain on the model and Phoenix write
      path for pre-v0.4.0 data
- [ ] **Task 6.7**: Record the retained known-defect control: issue #79, the 481
      chunks with dates taken from quoted text, the two source files responsible,
      and the date the decision was taken (2026-09-17, before seeding and before
      any reviewer saw the data). Note whether any reviewer reported it, since a
      null result is also a finding about the feedback instrument.
      Recorded under "Vector-store date defect retained deliberately" above:
      277 chunks from the 1 August 1901 sitting labelled
      `Wellington, 14th October, 1895`, 204 labelled `1501`. Left open until
      after the session for the "was it reported" outcome

## 7. After the session

- [ ] **Task 7.1**: Export and back up the Phoenix project immediately, before
      any reset. Annotations are the only source of truth for ratings
- [ ] **Task 7.2**: Confirm every prompt received the expected number of ratings,
      and record any that did not along with the reason. `make rater-check`
      reports rated spans and per-span rating counts; the export is the record
- [ ] **Task 7.2a**: Confirm `make rater-check` still exits clean on the final
      data — zero groups with no rater identity, zero with colliding
      identities. A collision would mean some rationales cannot be attributed,
      which matters for the IRR analysis and is easier to find now than later
- [ ] **Task 7.3**: Archive this change (`openspec archive release-inter-rater-v0-4-0`)
- [ ] **Task 7.4**: Archive `update-inter-rater-reviewer-ux` once its §6
      validation tasks are ticked. It must archive *after* this one, since its
      deltas add to the `inter-rater` capability this change creates
- [ ] **Task 7.5**: Close the issues the reviewer UX change fixes — #67, #70,
      #71, #72, #73 — with the verifying evidence
- [ ] **Task 7.6**: Deferred work now unblocked by the archive, in priority
      order: #78 (httpx/authlib conflict — a dependency bump, safe only once the
      tree is unfrozen), #75 (`_USER_FEEDBACK_NAMES`, which needs the
      fail-closed guard extended past author exclusion first), #77 (test env
      leakage), #76 (missing `is_inter_rater` on metadata-poor annotations),
      #74 (reviewer score matrix)
