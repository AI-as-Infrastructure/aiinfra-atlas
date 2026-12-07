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

## 2. Deploy

- [ ] 2.1 Deploy `main` to prod; confirm an organic answer carries linked `[n]`
- [ ] 2.2 Patch `ATLAS_VERSION` in place on prod to `Hansard 0.5.0` (never copy
      the env file over). Before any seeding: it stamps every seeded span

## 3. Test seed (Glen)

- [ ] 3.0 Snapshot the v0.4.0 pool **before deleting it**:
      `make citation-snapshot OUT=~/pool_v0.4.0_citations.json CONTROL_YEAR=1901`.
      Expect 100 prompts. Record the off-year count — it is the #79 control as
      v0.4.0 served it. Keep the file with the v0.4.0 manifest backup
- [ ] 3.1 Delete the v0.4.0 Phoenix project in the UI (Task 4.1 procedure),
      confirm 404, `rm -f data/seed_pool.json`
- [ ] 3.2 `make seed`; Phoenix verification 100/100 LLM and references spans
- [ ] 3.3 `make citation-check` over all 100 seeded answers. **Pass bar, set in
      advance: 100/100 compliant.** It checks every answer has `[n]`, every
      reference links to its citation list, every cited quotation appears in a
      document it cites, no reference list, `CITATION_LIMIT >= SEARCH_K`.
      Record the counts, including quotations verified and uncited. This is the
      first sample of the final prompt wording. On failure, record what failed
      and decide whether to adjust the prompt before 4.2 — do not hand-pick
      answers
- [ ] 3.3a `make citation-compare BASELINE=~/pool_v0.4.0_citations.json CONTROL_YEAR=1901`.
      Expect 100 identical, and the same off-year count as 3.0. A difference
      means retrieval is not reproducing, which must be understood before 4.2
- [ ] 3.4 Glen signs in, rates prompts in the playback, confirms `[n]` links
      open the right passage; record findings here

## 4. Final seed

- [ ] 4.1 Delete the test Phoenix project, confirm 404, `rm -f data/seed_pool.json`
- [ ] 4.2 `make seed`; verification 100/100
- [ ] 4.3 `make citation-check` on the final pool: 100/100, or reseed. Record
      the counts
- [ ] 4.3a `make citation-compare` against the 3.0 snapshot: 100 identical, same
      off-year count. Record both
- [ ] 4.4 Back up `data/seed_pool.json` alongside the Phoenix export
- [ ] 4.5 `make rater-check`: BALANCED, 100 of 100 seeded spans, cohort slots
      0 of 20, no annotations
- [ ] 4.6 No sign-ins from here except participants. Do not seed again

## 5. Release v0.5.0

- [ ] 5.1 Release notes `docs/releases/v0.5.0.md`: in-text citations, supersedes
      v0.4.0 for the study, v0.4.0 pool discarded unrated, the three disclosures
      in `proposal.md` (Study integrity)
- [ ] 5.2 Tag v0.5.0 on the commit prod ran for 4.2; publish the GitHub release
- [ ] 5.3 Record the Zenodo DOI in `CITATION.cff`, ReadMe and the release notes
- [x] 5.4 Note in `release-inter-rater-v0-4-0` Task 4.5 that it is superseded here

## 6. Study provenance

Extends section 6 of `release-inter-rater-v0-4-0`; record before participants.

- [ ] 6.1 v0.5.0 SHA and DOI
- [ ] 6.2 The decision and its date (2026-12-07, before any participant rated),
      with the reason: reviewer onboarding showed Citation Quality and Corpus
      Fidelity could not be rated efficiently without attached citations
- [ ] 6.3 The final pool's `citation-check` and `citation-compare` counts (4.3,
      4.3a), including the off-year count for the #79 control
- [ ] 6.4 The `CITATION_GUIDELINES` text as seeded (`backend/modules/system_prompts.py`
      at v0.5.0)
