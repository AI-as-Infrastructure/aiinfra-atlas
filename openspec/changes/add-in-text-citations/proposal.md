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
- **Supersedes Task 4.5 of `release-inter-rater-v0-4-0`** ("Do not seed again"):
  the study pool is reseeded with the new prompt and released as v0.4.1. v0.4.0
  and its DOI stay as they are.

## Impact

- Affected specs: `answer-citations` (new capability)
- Affected code: `backend/modules/system_prompts.py`,
  `frontend/src/components/ChatHistory.vue`,
  `frontend/src/components/InterRaterPlayback.vue`,
  `frontend/src/utils/citationRefs.js`
- Behaviour: every answer changes. Sessions seeded before and after this change
  are not comparable; the v0.4.0 study pool is discarded.
- Operations: prod deploy, two reseeds (Glen's test seed, then the final pool),
  `ATLAS_VERSION` bump, tag v0.4.1 with a new Zenodo DOI, `CITATION.cff` and
  release notes.
- Constraint: `CITATION_LIMIT` must be at least `SEARCH_K` (true for every
  shipped target), or the model can cite numbers the list does not show.
