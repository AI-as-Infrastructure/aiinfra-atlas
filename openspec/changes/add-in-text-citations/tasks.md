# Tasks

Order matters from section 3: any signed-in page load against a pool claims a
permanent cohort slot (v0.4.0 Task 4.4), and the design has no spare slots.

## 1. Code (PR #80)

- [x] 1.1 `CITATION_GUIDELINES`: IEEE `[n]` citations, exact quotation with
      ellipses, no reference list, no corpus-specific wording
- [x] 1.2 `frontend/src/utils/citationRefs.js`: shared linker; walks text nodes
      of the sanitized HTML, skips links and code, leaves out-of-range numbers
- [x] 1.3 `ChatHistory.vue`: numbered list, linked references, numbered modals
- [x] 1.4 `InterRaterPlayback.vue`: the same, for reviewers
- [x] 1.5 Linker edge cases checked in jsdom; frontend production build passes
- [ ] 1.6 Backend test suite passes (no new failures beyond the 11 known
      inter-rater / Phoenix failures)
- [ ] 1.7 Merge PR #80 to `main`

## 2. Deploy

- [ ] 2.1 Deploy `main` to prod; confirm an organic answer carries linked `[n]`
- [ ] 2.2 Patch `ATLAS_VERSION` in place on prod to `Hansard 0.4.1` (never copy
      the env file over)

## 3. Test seed (Glen)

- [ ] 3.1 Delete the v0.4.0 Phoenix project in the UI (Task 4.1 procedure),
      confirm 404, `rm -f data/seed_pool.json`
- [ ] 3.2 `make seed`; Phoenix verification 100/100 LLM and references spans
- [ ] 3.3 Run the citation compliance check over all 100 seeded answers: every
      answer has `[n]`, no number above `CITATION_LIMIT`, no reference list.
      Record the counts
- [ ] 3.4 Glen signs in, rates prompts in the playback, confirms `[n]` links
      open the right passage; record findings here

## 4. Final seed

- [ ] 4.1 Delete the test Phoenix project, confirm 404, `rm -f data/seed_pool.json`
- [ ] 4.2 `make seed`; verification 100/100
- [ ] 4.3 Repeat 3.3 on the final pool; record the counts
- [ ] 4.4 Back up `data/seed_pool.json` alongside the Phoenix export
- [ ] 4.5 `make rater-check`: BALANCED, 100 of 100 seeded spans, cohort slots
      0 of 20, no annotations
- [ ] 4.6 No sign-ins from here except participants. Do not seed again

## 5. Release v0.4.1

- [ ] 5.1 Release notes `docs/releases/v0.4.1.md`: in-text citations, supersedes
      v0.4.0 for the study, v0.4.0 pool discarded unrated
- [ ] 5.2 Tag v0.4.1 on the commit prod ran for 4.2; publish the GitHub release
- [ ] 5.3 Record the Zenodo DOI in `CITATION.cff`, ReadMe and the release notes
- [x] 5.4 Note in `release-inter-rater-v0-4-0` Task 4.5 that it is superseded here
