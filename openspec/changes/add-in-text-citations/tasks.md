# Tasks

Order matters from section 3: any signed-in page load against a pool claims a
permanent cohort slot (v0.4.0 Task 4.4), and the design has no spare slots.
Task 3.0 must run before 3.1: once the v0.4.0 project is deleted, its citation
lists cannot be recovered for comparison.

## 1. Code (PR #80)

- [x] 1.1 `CITATION_GUIDELINES`: IEEE `[n]` citations, exact quotation with
      ellipses, no reference list, no corpus-specific wording
- [x] 1.2 `frontend/src/utils/citationRefs.js`: shared linker; walks text nodes
      of the sanitized HTML, skips links and code, leaves out-of-range numbers
- [x] 1.3 `ChatHistory.vue`: numbered list, linked references, numbered modals
- [x] 1.4 `InterRaterPlayback.vue`: the same, for reviewers
- [x] 1.5 Linker edge cases checked in jsdom; frontend production build passes
- [x] 1.6 Backend test suite passes (no new failures beyond the 11 known
      inter-rater / Phoenix failures). 2026-12-07: 142 passed, 12 failed on this
      branch; `main` fails the same 12. The 12th, `test_cors_methods_restricted`,
      needs the embedding model from Hugging Face and fails offline
- [x] 1.6a Gates: `make citation-check` (`utils/scripts/citation_compliance_check.py`,
      with cited-quotation verification) and `make citation-snapshot` /
      `make citation-compare` (`utils/scripts/pool_citation_snapshot.py`).
      Pure logic unit-tested (21 tests); neither has yet run against Phoenix
- [x] 1.6b Study-integrity assessment recorded in `proposal.md`; release
      renumbered v0.5.0; reviewer briefing and gates added to `docs/inter_rater.md`
- [x] 1.7 Merge PR #80 to `main` (2026-12-07, `2369c4e`)
- [x] 1.8 IEEE display order (2026-12-08): cited documents numbered by first
      appearance, then uncited in context order, in both views' links, lists
      and modals; stored data keeps context numbers. `citationOrder()` and
      `orderedCitations()` in `citationRefs.js`. Checked in jsdom against the
      prod test answer (`[19] [1] [2] [3] [6]` → `[1]`..`[5]`), ranges, lists,
      out-of-range, code and links; production build passes. Prompted by the
      first prod test answer opening with `[19]`

## 2. Deploy

- [x] 2.1 Deploy `main` to prod; confirm an organic answer carries linked `[n]`
      *Covered by 3.4 (main-app regression on prod, 2026-12-10)*
- [x] 2.2 (2026-12-08, by the user) Patch `ATLAS_VERSION` in place on prod to `Hansard 0.5.0` (never copy
      the env file over). Before any seeding: it stamps every seeded span

## 3. Test seed (Glen)

- [x] 3.0 Snapshot the v0.4.0 pool. *Done 2026-12-07 from the backup*, since
      Phoenix Cloud closed and the live project is gone
      (`update-phoenix-self-hosted`): `pool_citation_snapshot.py snapshot
      --from-backup ~/data_backup/phoenix/2026/11/28/Hansard-Interrating/spans.parquet
      --manifest ~/seed_pool_2026-10-29.json --year 1901` →
      `~/pool_v0.4.0_citations.json` (mode 600). **100 prompts. #79 control: 2
      citations dated outside 1901, 2 distinct passages, in 2 prompts**
      (`Wellington, 14th October, 1895`; `Tuesday, 8th October, 1501`). Of the
      481 defective chunks, the v0.4.0 pool served 2
- [x] 3.0a **Next session starts here (handover 2026-12-08).** State: prod
      runs `6b0c225` in *normal* mode (`INTER_RATER_ENABLED=false`,
      project Hansard-Prod); PyJWT 2.15.1; SSH key exchange post-quantum;
      `feedback-e2e` and `phoenix-load` pass. The user has manually tested the
      main app. Steps, in order:
      1. Write and run `make rater-e2e` on prod, modelled on
         `utils/scripts/feedback_e2e_check.py`: temporary env file with a
         throwaway Phoenix project, scratch Redis, `INTER_RATER_ENABLED=true`, a
         small allocation (answers × max ratings = reviewers × sessions) and
         its own manifest path (never `data/seed_pool.json`). Launch the app
         with `backend.modules.auth._get_cloudflare_jwks` patched to a test
         RSA key, so the real Cloudflare JWT check runs on test tokens. Seed a
         few real questions, then 4 reviewers fetch sessions and submit all six
         scales with rationales and faults through the UI's endpoint; check
         history and stats; verify `[inter-rating-N] <scale>` annotations on
         the original spans, `rater-check` and `citation-check` on the small
         pool; delete the project.
         *Written 2026-12-08* (`utils/scripts/rater_e2e_check.py`, 3 answers ×
         4 reviewers; adds forged-token, repeat and full-answer refusals and a
         no-email check). JWT path checked locally (valid accepted; wrong key,
         wrong audience refused). **PASS on prod 2026-12-08**; project deleted
      2. Switch the prod env to inter-rating mode, patched in place (reference:
         `~/env.production.before-normal-mode.*` on prod); the user restarts
      3. Tasks 3.1–3.3a below, then hand to Glen (3.5), then section 4
- [x] 3.1 Clear the study project on self-hosted Phoenix: `make seed-reset`
      (deletes `Hansard-Interrating`, which now holds only test traffic, and
      the manifest; needs `PHOENIX_ADMIN_API_KEY`, set on prod). The v0.4.0 manifest is backed
      up at `~/seed_pool_2026-10-29.json`. Confirm `rater-check` then reports
      no manifest
- [x] 3.2 `make seed`; Phoenix verification 100/100 LLM and references spans
- [x] 3.3 `make citation-check` over all 100 seeded answers. **Pass bar, set in
      advance: 100/100 compliant.** It checks every answer has `[n]`, every
      reference links to its citation list, every cited quotation appears in a
      document it cites, no reference list, `CITATION_LIMIT >= SEARCH_K`.
      Record the counts, including quotations verified and uncited. This is the
      first sample of the final prompt wording. On failure, record what failed
      and decide whether to adjust the prompt before 4.2 — do not hand-pick
      answers
      *2026-12-08, first run: FAIL, 80/100.* 576 references (5.8 per answer);
      distinct cited 4.8 per answer (min 0, max 17) of 20; quotations 313
      verified, 18 not, 102 uncited. 18 answers each had a cited quotation found
      in no listed document, 2 had no `[n]`. `make citation-explain` showed
      the quotations it printed were faithful with the source's OCR errors
      corrected ("IS72" → "1872" at 0.97, "affair." → "affairs" at 0.90).
      **Checker changed after the first run** (disclose): a quotation also
      matches when its words and order are the source's and each differing
      word is an OCR-level misspelling (≤1 edit to 3 letters, ≤2 beyond; at
      most 1 per 8 words); NFKD folding (Māori = Maori, ½). Accepted
      corrections are counted and listed by `--explain` for audit.
      *Re-run: 87/100.* 320 quotations verified (7 with OCR-level corrections,
      all genuine OCR fixes but one spelling normalisation, honorable →
      honourable), 11 not, 102 uncited. Of the 11: 6 faithful but beyond the
      checker (words split or joined by OCR, a stray OCR word, two printed
      columns interleaved), 1 with an editorial "[Britain]", 4 misquotations
      (`6cd75a1f` "no more" → "the most successful representative",
      `51f04667` "the" → "an excess", `a401436e` "in developing" → "to
      develop", `24cde09d` "beat the Australian manufacturers"). 2 answers
      with no `[n]` (`38adfc45`, `771f99a5`). No unlinkable reference, no
      reference list.
      **Decision 2026-12-08 (option 1): prompt unchanged.** The bar covers the
      citation mechanism (every reference links, no reference list); answers
      without `[n]` and unverified quotations are reported, not failed, since
      reviewers rate them. `proposal.md` Conditions amended. On that bar the
      test seed passes 100/100
- [x] 3.3a `make citation-compare BASELINE=~/pool_v0.4.0_citations.json CONTROL_YEAR=1901`.
      Expect 100 identical, and the same off-year count as 3.0. A difference
      means retrieval is not reproducing, which must be understood before 4.2
      *2026-12-08: FAIL.* Off-year control unchanged (2 citations, the same 2
      passages, 2 prompts); some citation lists differ (counts to record). No
      retrieval code has changed since v0.4.0. 21 identical, 66 same passages
      in a new order, 13 different, 0 missing. **Cause: `rrf_merge`
      (`backend/modules/hybrid_search.py`) breaks RRF score ties by set
      iteration order, which varies with each process's hash seed.** Ties are
      common in RRF, so every restart can reorder tied passages and swap which
      passage takes the last places. v0.4.0's order was one such draw and
      cannot be reproduced. Not the dependency upgrade (`ccc343b`), as first
      suspected. Confirmed locally on the old code: two hash seeds, 3
      questions, one list reordered
- [x] 3.3b Fix and verify (2026-12-08). `rrf_merge` breaks ties by best single
      rank, then id (`backend/modules/hybrid_search.py`, tests in
      `test_hybrid_search.py`, one across four hash seeds). `make
      retrieval-snapshot` (`pool_citation_snapshot.py snapshot
      --from-retrieval`) records the seed questions' citation lists from
      retrieval alone, as `query.py` builds them; locally two runs of the fix
      agree 3/3. On prod, after deploying and restarting:
      `make retrieval-snapshot OUT=~/retrieval_v0.5.0_a.json CONTROL_YEAR=1901`,
      the same to `_b`, then `make citation-compare
      BASELINE=~/retrieval_v0.5.0_a.json CURRENT=~/retrieval_v0.5.0_b.json`.
      **Bar: 100 identical.** Record the off-year count: the #79 control
      as v0.5.0 serves it. `proposal.md` Conditions amended
      *2026-12-10: snapshots taken 2026-12-08 compared.* Same passages
      100/100; identical order 99/100 (UK army reforms prompt: three passages
      rotate at ranks 7-9). #79 control: 2 citations outside 1901, 2 distinct
      passages, 2 prompts (as v0.4.0). **Decision 2026-12-10: accept and
      disclose;** bar amended to same passages 100/100, reordering counted
- [x] 3.4 **Regression, main app** (before Glen): ask several questions in
      the chat view. Every answer shows linked `[n]`; each opens the right
      numbered passage; the list and the view-all modal are numbered to match;
      citation hover cards still behave (#71); feedback on an answer lands in
      Phoenix as an annotation on that span. *Done 2026-12-10 by the user*
- [x] 3.5 **Regression, inter-rating** on the test seed. Glen signs in, works
      through the playback: `[n]` links open the right passage; tooltips (#70),
      history, Back/reload (#72, #73) and the header count (#67) still behave.
      Then confirm in Phoenix that his ratings are annotations on the original
      spans as `[inter-rating-N] <scale>` with all six scales, rationales and
      faults, and `make rater-check` reports every group attributable. Record
      findings here. Test ratings are discarded by 4.1
      *Done by Glen 2026-12-09; the user rated one more 2026-12-10 after the
      inter-rater citation modals were changed to show the full chunk
      (`70663fe`). `rater-check`: 4 rated spans, all six scales each, all
      attributable.* Prod had `INTER_RATER_DEFAULT_UI=false` for the main-app
      regression; set to `true` 2026-12-10 before the final seed

## 4. Final seed

- [x] 4.1 Delete the test Phoenix project, confirm 404, `rm -f data/seed_pool.json`
- [x] 4.2 `make seed`; verification 100/100
- [x] 4.3 `make citation-check` on the final pool: 100/100 (every reference
      links, no reference list), or reseed. Record the counts, including the
      reported ones (no `[n]`, unverified quotations, OCR corrections)
- [x] 4.3a `make citation-compare BASELINE=~/retrieval_v0.5.0_a.json CONTROL_YEAR=1901`:
      same passages 100/100, reorderings counted (amended 2026-12-10; was 100 identical), off-year count as in 3.3b. Record both. (Was: against
      the 3.0 v0.4.0 snapshot, which 3.3a showed cannot match)
      *2026-12-10 (prod `b48825a`):* 4.1 project 404, manifest removed. 4.2
      100/100 seeded, Phoenix 100/100 LLM and references spans (log
      `~/seed_final_20261210-0056.log`). 4.3 PASS: 100/100 compliant; 589
      references (5.9 per answer); distinct cited 4.9 per answer (0-13 of
      20); quotations 332 verified (6 with OCR-level corrections), 13 not,
      105 uncited; 1 answer without `[n]`. 4.3a: 97 identical, 1 reordered,
      2 with one passage different; #79 control 2 citations outside 1901, 2
      passages, 2 prompts (1895, 1501), as v0.4.0. **Bar dropped** (the
      final pool is a fresh rating group); counts disclosed. Final pool
      snapshot `~/pool_v0.5.0_final_citations.json`
- [x] 4.4 Back up `data/seed_pool.json` alongside the Phoenix export
      *`~/seed_pool_2026-12-10.json` and `~/data_backup/phoenix/2026/12/10/`
      (with the pool snapshot; synced to USB nightly); sha256 `f48cb312...`*
- [x] 4.5 `make rater-check`: BALANCED, 100 of 100 seeded spans, cohort slots
      0 of 20, no annotations
      *PASS 2026-12-10: BALANCED 400/400, 100 of 100 spans, cohort slots 0 of
      20, no annotations*
- [x] 4.6 No sign-ins from here except participants. Do not seed again

## 5. Release v0.5.0

- [x] 5.1 Release notes `docs/releases/v0.5.0.md`: in-text citations, supersedes
      v0.4.0 for the study, v0.4.0 pool discarded unrated, the three disclosures
      in `proposal.md` (Study integrity)
- [x] 5.2 Tag v0.5.0 on the commit prod ran for 4.2; publish the GitHub release
- [x] 5.3 Record the Zenodo DOI in `CITATION.cff`, ReadMe and the release notes
- [x] 5.4 Note in `release-inter-rater-v0-4-0` Task 4.5 that it is superseded here
- [x] 5.5 `CITATION.cff`: `version: 0.5.0` and `date-released:` the GitHub
      release date (currently `0.4.0` / `2026-10-30`). Keep the concept DOI as
      the identifier, as for v0.4.0; confirm the author list and ORCIDs
- [x] 5.6 `ReadMe.md` "Major Releases": add a v0.5.0 line above v0.4.0, in the
      same form — release URL and version DOI
- [ ] 5.7 Archive the OpenSpec changes, once each one's remaining tasks are done:
      `update-phoenix-self-hosted` and `add-in-text-citations` after the
      release (`openspec archive <id>`). `release-inter-rater-v0-4-0` and
      `update-inter-rater-reviewer-ux` wait for their post-session tasks, and
      `release-inter-rater-v0-4-0` must archive first: the reviewer UX change
      adds to the `inter-rater` capability it creates. Run
      `openspec validate --strict` after each

## 6. Study provenance

Extends section 6 of `release-inter-rater-v0-4-0`; record before participants.

- [x] 6.1 v0.5.0 SHA and DOI: tag on `c5a845f` (prod ran `b48825a` for the seed; the
      difference is docs only), DOI 10.5281/zenodo.25029377, published 2026-12-10
- [x] 6.2 The decision and its date (2026-12-07, before any participant rated),
      with the reason: reviewer onboarding showed Citation Quality and Corpus
      Fidelity could not be rated efficiently without attached citations
- [x] 6.3 The final pool's `citation-check` and `citation-compare` counts (4.3,
      4.3a), including the off-year count for the #79 control (recorded at 4.5
      above and in the v0.5.0 release notes)
- [x] 6.4 The `CITATION_GUIDELINES` text as seeded (`backend/modules/system_prompts.py`
      at v0.5.0; fixed by the tag; last changed in `41de46d`, before the test seed, so the test and final pools used the same wording)
