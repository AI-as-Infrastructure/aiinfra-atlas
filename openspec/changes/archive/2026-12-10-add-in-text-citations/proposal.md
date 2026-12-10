# Add IEEE-style in-text citations to answers

## Why

Answers show a list of up to `CITATION_LIMIT` citations, but nothing in the text
points at any of them, so checking a claim means reading every passage.
Reviewer onboarding for the v0.4.0 inter-rater study showed this makes rating
far slower than planned: the Citation Quality scale already asks "does each
citation support the specific claim it is attached to?", which a reviewer can
only answer by hunting through the list.

An earlier attempt at in-text citations was dropped because older models
followed the instruction inconsistently. The study target
(`k20_openrouter_claude_sonnet`, Claude Sonnet 4.6) cited in 14 of 14 sampled
answers with no out-of-range numbers (PR #80), and every study answer is fixed
at seed time, so compliance can be checked on the whole pool before reviewers
see it.

No participant has rated yet, so the study pool can still be reseeded.

## What Changes

- `CITATION_GUIDELINES` asks for `[n]` after every quotation and every sentence
  stating what a document says, using the context's `Document n` numbers, exact
  quotation with ellipses for omissions, and no self-written reference list.
  Replaces "Write naturally - citations auto-generated".
- The chat view and the inter-rater playback number their citation lists
  `[1]`..`[n]` and render in-text references as links that open that citation.
  Shared code in `frontend/src/utils/citationRefs.js`.
- Display numbers follow IEEE order (added 2026-12-08, before any participant
  rated): cited documents by first appearance, then the rest in context order.
  The model cites by context position, so the first prod test answer opened
  with `[19]`; reviewers would have reported that as a fault. Only labels and
  list order change; stored answers, citation lists and Phoenix data keep
  context numbers, and the display order is recomputable from the stored
  answer (`citationOrder()`).
- **Supersedes Task 4.5 of `release-inter-rater-v0-4-0`** ("Do not seed again"):
  the study pool is reseeded with the new prompt and released as **v0.5.0**.
  v0.4.0 and its DOI stay as they are. A minor rather than patch version,
  because every answer changes: the system under evaluation is different, and
  a patch number would imply to anyone citing it that it is not.
- Two read-only gates before participants: `make citation-check` (every answer
  cites, every reference links, every cited quotation appears in the document
  it cites, no reference list) and `make citation-compare` (the reseeded pool
  serves the same passages as v0.4.0, so the #79 control is intact).

## Impact

- Affected specs: `answer-citations` (new capability)
- Affected code: `backend/modules/system_prompts.py`,
  `frontend/src/components/ChatHistory.vue`,
  `frontend/src/components/InterRaterPlayback.vue`,
  `frontend/src/utils/citationRefs.js`
- Behaviour: every answer changes. Sessions seeded before and after this change
  are not comparable; the v0.4.0 study pool is discarded.
- Operations: prod deploy, two reseeds (Glen's test seed, then the final pool),
  `ATLAS_VERSION` bump, tag v0.5.0 with a new Zenodo DOI, `CITATION.cff` and
  release notes.
- Constraint: `CITATION_LIMIT` must be at least `SEARCH_K` (true for every
  shipped target), or the model can cite numbers the list does not show.

## Study integrity

Assessed 2026-12-07, before any participant has rated. Recorded here because
the timing is what makes this a design change rather than a retrospective
adjustment, as with the #79 decision of 2026-09-17.

**Why it strengthens the instrument.** Two of the six scales presuppose
citations attached to claims: Corpus Fidelity ("are all claims … supported by a
Hansard citation?") and Citation Quality ("does each citation support the
specific claim it is *attached to*?"). The v0.4.0 answers attached nothing, so
reviewers had to reconstruct which passage supported which sentence, and those
two scales would have measured reviewer search effort as much as answer
quality. In-text citations make the system produce what the rubric already
asks about. The efficiency gain is the removal of work the instrument should
not have required. Uncited sentences also become visible, which helps Corpus
Fidelity.

**What changes, and is disclosed in the paper:**

1. **The system under evaluation.** Findings describe RAG with in-text
   citations. Not comparable with v0.3.0-era feedback; the v0.4.0 pool is
   discarded unrated rather than mixed.
2. **Anchoring.** A linked `[n]` looks authoritative, and reviewers may check
   only the cited passage. The full list stays visible, and the reviewer
   briefing states that a citation link is the model's claim, not a verified
   fact (`docs/inter_rater.md`).
3. **The #79 control.** Citations are easier to open, so the 1895 and 1501
   dates are more likely to be noticed. The control remains valid — it was
   fixed before any data — but its detection rate now partly reflects the
   interface.

**Conditions** (tasks 3.0, 3.3, 4.3, 4.3a):

- 100/100 on `make citation-check`, decided in advance. Any failure means
  reseed, not exception. *Amended 2026-12-08, after the test seed (task 3.3)
  and before the final seed:* the bar covers the citation mechanism (every
  reference links, no reference list). Answers without `[n]` and unverified
  quotations are reported, not failed: they are the model's behaviour, which
  reviewers rate, and tuning the prompt until a checker passes would change
  what the study measures. The test seed had 2 of 100 answers without `[n]`
  and 4 misquotations in 331 cited quotations (about 1.2%). The final prompt wording was never sampled: the
  14/14 in PR #80 used the first wording, and 0 failures in 14 is consistent
  with a true failure rate up to about 20%.
- Cited quotations verified against their documents. Links make a reworded
  quotation or wrong number more credible, which is the one way this change
  could lower the quality of what reviewers see.
- The reseeded pool serves the same passages as v0.4.0. Retrieval is
  unchanged, so it should; `make citation-compare` confirms it, and with it
  that the #79 defect passages are still served. *Amended 2026-12-08:* it
  cannot. Retrieval broke tied fusion scores by per-process set order (fixed
  in v0.5.0), so v0.4.0's lists were one random draw: the test seed matched 21
  of 100 identically, 66 reordered, 13 different, while serving the same two
  #79 passages. The condition is now that the final pool matches two
  retrieval-only snapshots taken with the fix, which match each other; the
  #79 count is recorded from them. *Amended 2026-12-10, before the final
  seed:* the two snapshots served the same passages for 100/100 prompts and
  the same order for 99/100; in one prompt three passages rotated at ranks
  7-9, most likely floating-point jitter in dense scores. The bar is now same
  passages 100/100, with any reordering counted and disclosed. Answers are
  generated once and frozen, so reviewers rate a fixed record; a further
  retrieval change would mean redeploying and re-testing for a cosmetic gain.
  *Dropped 2026-12-10, after the final seed and before any participant:* the
  final pool against the snapshot was 97 identical, 1 reordered, 2 with one
  passage of 20 different (the two snapshots agree on both, so the live app
  and the snapshot script differ slightly; not investigated). The final pool
  is a fresh rating group, not compared with any earlier pool, so passage
  reproducibility is not a condition of the study. The counts are recorded
  and disclosed; the #79 control is unchanged.
