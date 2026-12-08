"""
Read-only check that every answer in the study pool carries usable in-text
citations (add-in-text-citations, tasks 3.3 and 4.3).

Fails only when the citation mechanism is broken: a reference that does not
link, a self-written reference list, an incomplete pool or citation list,
CITATION_LIMIT < SEARCH_K. An answer with no `[n]` and a cited quotation not
found in its document are the model's behaviour, which reviewers rate: they
are counted and listed, not failed (decided 2026-12-08 after the test seed).

Reads the pool through the allocator's own reader, so it checks exactly the
answers and citation lists reviewers are served. For each answer:

  * at least one `[n]` reference;
  * every reference resolves to an entry in that answer's citation list — the
    frontend leaves any other number as plain text, so the reviewer cannot
    follow it;
  * no self-written reference list;
  * every cited quotation appears in a document it cites. A linked `[n]` makes
    a quotation look verified, so a reworded quote or a wrong number is the
    failure that matters most. Each ellipsis-separated fragment is matched on
    letters and digits only, so punctuation, case, whitespace and line-break
    hyphenation do not count against it.

Also checks the config constraint the proposal names: CITATION_LIMIT >= SEARCH_K,
or the model can cite documents the list does not show.

Prints counts, and qa_ids with questions for failing answers. Prints only the
first words of a failing quotation, never whole answers. Reads Phoenix; writes
nothing. Exits non-zero on any failure.

A quotation also matches when its only differences from the source are
OCR-level misspellings the model corrected ("IS72" quoted as "1872"); see
`ocr_corrections`. They are counted, and listed by `--explain`.

`--explain` (`make citation-explain`) prints, for each failing quotation, the
whole quotation and the closest passage in the documents it cites and in the
whole list, with a similarity score, to tell a reworded quotation from an
invented one; and every OCR-level correction accepted, for audit. It prints corpus text and quotations, never whole answers.

Usage:
    ENV_FILE=config/.env.production make citation-check
"""

from __future__ import annotations

import argparse
import asyncio
import difflib
import re
import unicodedata
import sys
from pathlib import Path

# Same pattern and expansion as frontend/src/utils/citationRefs.js.
CITE_REF_RE = re.compile(r"\[(\d{1,2}(?:\s*[,–-]\s*\d{1,2})*)\]")

# A reference list: a heading line, or two or more lines opening with [n].
REF_HEADING_RE = re.compile(
    r"^\s*(?:#+\s*|\*\*)?(references|sources|bibliography|works cited|citations)\b[\s:*]*$",
    re.IGNORECASE | re.MULTILINE,
)
REF_ENTRY_RE = re.compile(r"^\s*(?:[-*]\s*)?\[\d{1,2}\]\s+\S", re.MULTILINE)

# Double-quoted passages, straight or curly. Single quotes are left alone:
# they collide with apostrophes.
QUOTE_RE = re.compile(r"[\"“]([^\"“”\n]+)[\"”]")
ELLIPSIS_RE = re.compile(r"\.\s?\.\s?\.|…")
# A quotation's citation must follow it in the same clause.
CITE_GAP_MAX = 150
# Fragments shorter than this (letters and digits) are too short to verify.
MIN_FRAGMENT = 8
# Quotations of fewer words are treated as terms, not evidence.
MIN_QUOTE_WORDS = 4


def passage_text(citation: dict) -> str:
    """The full passage the model saw. A citation's `text` and `quote` are
    ~300-character excerpts; `full_content` holds the whole chunk."""
    for key in ("full_content", "content", "text"):
        if citation.get(key):
            return str(citation[key])
    return ""


def expand_cite_numbers(group: str) -> list[int]:
    numbers: list[int] = []
    for part in group.split(","):
        bounds = [int(s.strip()) for s in re.split(r"[–-]", part)]
        if len(bounds) == 2 and bounds[1] >= bounds[0] and bounds[1] - bounds[0] <= 30:
            numbers.extend(range(bounds[0], bounds[1] + 1))
        elif len(bounds) == 1:
            numbers.append(bounds[0])
    return numbers


def _alnum(text: str) -> str:
    # Decompose first, so "Māori" matches "Maori" and "½" keeps its digits
    text = unicodedata.normalize("NFKD", text.lower())
    return re.sub(r"[^a-z0-9]", "", text)


def _words(text: str) -> list[str]:
    return [w for w in (_alnum(t) for t in text.split()) if w]


def _edits(a: str, b: str) -> int:
    """Levenshtein distance."""
    row = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        prev, row[0] = row[0], i
        for j, cb in enumerate(b, 1):
            prev, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, prev + (ca != cb))
    return row[-1]


def ocr_corrections(fragment: str, text: str) -> list[tuple[str, str]] | None:
    """
    The fragment word for word in `text`, allowing OCR-level misspellings.

    Hansard OCR has errors ("IS72", "affair."), which a model quoting faithfully
    silently corrects. A quotation still matches if it has the source's words in
    the source's order and each differing word is within OCR distance (1 edit up
    to 3 letters, 2 beyond), at most one per 8 words. Returns the corrections
    (quoted, source) of the closest match, or None. No word may be added,
    dropped or moved, so rewording still fails.
    """
    q, d = _words(fragment), _words(text)
    allowed = max(1, len(q) // 8)
    best = None
    for i in range(len(d) - len(q) + 1):
        fixes = []
        for got, src in zip(q, d[i:i + len(q)]):
            if got != src:
                if _edits(got, src) > (1 if max(len(got), len(src)) <= 3 else 2):
                    break
                fixes.append((got, src))
                if len(fixes) > allowed:
                    break
        else:
            if best is None or len(fixes) < len(best):
                best = fixes
    return best


def check_quotes(answer: str, texts: list[str]) -> dict:
    """Match each cited quotation against the documents it cites."""
    docs = [_alnum(t) for t in texts]
    matched = uncited = 0
    corrected: list[tuple[str, list[tuple[str, str]]]] = []
    mismatched: list[str] = []
    rejected: list[tuple[str, list[int], str]] = []
    for quote in QUOTE_RE.finditer(answer):
        body = quote.group(1)
        if len(body.split()) < MIN_QUOTE_WORDS:
            continue
        after = answer[quote.end():quote.end() + CITE_GAP_MAX]
        ref = CITE_REF_RE.search(after)
        if not ref or re.search(r"[\"“\n]", after[:ref.start()]):
            uncited += 1
            continue
        # [3][7] is two adjacent groups; the quotation is attributed to both.
        cite_text, rest = ref.group(0), after[ref.end():]
        group_numbers = expand_cite_numbers(ref.group(1))
        while (nxt := re.match(r"[\s,]*" + CITE_REF_RE.pattern, rest)):
            cite_text += nxt.group(0).strip(" ,")
            group_numbers += expand_cite_numbers(nxt.group(1))
            rest = rest[nxt.end():]
        numbers = [n for n in group_numbers if 1 <= n <= len(docs)]
        if not numbers:
            continue  # reported as an unlinkable reference
        fragments = [f for f in (_alnum(p) for p in ELLIPSIS_RE.split(body)) if len(f) >= MIN_FRAGMENT]
        if not fragments:
            continue
        if all(any(f in docs[n - 1] for n in numbers) for f in fragments):
            matched += 1
            continue
        parts = [p for p in ELLIPSIS_RE.split(body) if len(_alnum(p)) >= MIN_FRAGMENT]
        fixes = []
        for part in parts:
            found = [c for c in (ocr_corrections(part, texts[n - 1]) for n in numbers) if c is not None]
            if not found:
                break
            fixes += min(found, key=len)
        else:
            matched += 1
            corrected.append((body, fixes))
            continue
        elsewhere = [i + 1 for i, d in enumerate(docs) if all(f in d for f in fragments)]
        words = " ".join(body.split()[:6])
        where = f"found in [{', '.join(map(str, elsewhere))}]" if elsewhere else "not in any listed document"
        mismatched.append(f'"{words}..." cited {cite_text}, {where}')
        rejected.append((body, numbers, cite_text))
    return {"matched": matched, "uncited": uncited, "mismatched": mismatched,
            "rejected": rejected, "corrected": corrected}


def closest_passage(quote: str, text: str) -> tuple[float, str]:
    """The window of `text` most like `quote`, word for word, and its ratio."""
    norm = lambda w: _alnum(w)  # noqa: E731
    q = [norm(w) for w in quote.split() if norm(w)]
    words = text.split()
    normed = [norm(w) for w in words]
    best, at = 0.0, 0
    width = len(q)
    for i in range(max(1, len(words) - width + 1)):
        ratio = difflib.SequenceMatcher(None, q, normed[i:i + width], autojunk=False).ratio()
        if ratio > best:
            best, at = ratio, i
    return best, " ".join(words[at:at + width])


def explain_quotes(answer: str, texts: list[str]) -> list[str]:
    """For each quotation check_quotes rejects: the quotation and its nearest passages."""
    lines = []
    for body, cited, cite_text in check_quotes(answer, texts)["rejected"]:
        lines.append(f'quotation: "{" ".join(body.split())}"  cited {cite_text}')
        for n in cited:
            ratio, window = closest_passage(body, texts[n - 1])
            lines.append(f"  closest in [{n}] ({ratio:.2f}): {window}")
        scored = [(closest_passage(body, t), i + 1) for i, t in enumerate(texts) if i + 1 not in cited]
        if scored:
            (ratio, window), n = max(scored)
            lines.append(f"  closest elsewhere [{n}] ({ratio:.2f}): {window}")
    return lines


def check_answer(answer: str, texts: list[str]) -> dict:
    """Return the references found and any problems for one answer."""
    count = len(texts)
    cited: set[int] = set()
    references = 0
    out_of_range: list[str] = []
    for match in CITE_REF_RE.finditer(answer):
        numbers = expand_cite_numbers(match.group(1))
        if not numbers or any(n < 1 or n > count for n in numbers):
            out_of_range.append(match.group(0))
            continue
        references += 1
        cited.update(numbers)

    # problems fail the check: the citation mechanism is broken. reported are
    # the model's own citing and quoting, which reviewers rate (Citation
    # Quality, Corpus Fidelity): counted and listed, not failed.
    problems, reported = [], []
    if references == 0:
        reported.append("no in-text citation")
    if out_of_range:
        problems.append(f"unlinkable reference(s) {', '.join(out_of_range[:5])} (list has {count})")
    if REF_HEADING_RE.search(answer) or len(REF_ENTRY_RE.findall(answer)) >= 2:
        problems.append("self-written reference list")
    quotes = check_quotes(answer, texts)
    reported.extend(f"quotation {m}" for m in quotes["mismatched"])
    return {"references": references, "cited": cited, "quotes": quotes,
            "problems": problems, "reported": reported}


def _short(text: str, width: int = 88) -> str:
    text = " ".join(str(text or "").split())
    return text if len(text) <= width else text[: width - 3] + "..."


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--explain", action="store_true",
                        help="show each failing quotation beside its closest passages")
    args = parser.parse_args()
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from backend.modules.config import get_citation_limit, get_search_k
    from backend.services.inter_rater_pool import inter_rater_pool
    from backend.services.inter_rater_service import inter_rater_service

    failed = False
    citation_limit, search_k = get_citation_limit(), get_search_k()
    print(f"Project:          {inter_rater_service.project_name}")
    print(f"CITATION_LIMIT:   {citation_limit}   SEARCH_K: {search_k}")
    if citation_limit < search_k:
        print("  *** CITATION_LIMIT < SEARCH_K — the model can cite documents the list omits ***")
        failed = True

    manifest = inter_rater_pool.load()
    if manifest is None:
        print("\nNo study pool manifest — seed first.")
        return 1
    sessions, _, _ = await inter_rater_service._get_pool(
        include_citations=True, publish_shared=False
    )
    print(f"Pool:             {len(sessions)} answers in Phoenix, "
          f"{len(manifest['qa_ids'])} in manifest")
    if len(sessions) != len(manifest["qa_ids"]):
        print("  *** pool incomplete — not every seeded answer can be checked ***")
        failed = True

    compliant = total_refs = quotes_matched = quotes_uncited = quotes_bad = 0
    corrections = []
    noted = []
    uncited_answers = 0
    distinct: list[int] = []
    failures = []
    for session in sorted(sessions, key=lambda s: str(s.get("qa_id"))):
        citations = session.get("citations") or []
        texts = [passage_text(c) for c in citations]
        result = check_answer(str(session.get("answer") or ""), texts)
        if len(citations) != citation_limit:
            result["problems"].append(f"citation list has {len(citations)}, expected {citation_limit}")
        total_refs += result["references"]
        quotes_matched += result["quotes"]["matched"]
        quotes_uncited += result["quotes"]["uncited"]
        quotes_bad += len(result["quotes"]["mismatched"])
        corrections += [(session, body, fixes) for body, fixes in result["quotes"]["corrected"]]
        distinct.append(len(result["cited"]))
        if result["problems"]:
            failures.append((session, result["problems"]))
        else:
            compliant += 1
        if result["reported"]:
            noted.append((session, result["reported"]))
        uncited_answers += result["references"] == 0

    n = len(sessions) or 1
    print(f"\nCompliant:        {compliant} of {len(sessions)} "
          f"(every [n] links, no reference list)")
    print(f"No [n] at all:    {uncited_answers} answer(s) (reported, not failed)")
    print(f"References:       {total_refs} total, {total_refs / n:.1f} per answer")
    if distinct:
        print(f"Distinct cited:   {sum(distinct) / n:.1f} per answer "
              f"(min {min(distinct)}, max {max(distinct)}) of {citation_limit} listed")
    print(f"Quotations:       {quotes_matched} verified in the cited document "
          f"({len(corrections)} with OCR-level corrections), "
          f"{quotes_bad} not, {quotes_uncited} with no citation (reported, not failed)")
    if args.explain and corrections:
        print("\nOCR-level corrections (quoted <- source), for audit:")
        for session, body, fixes in corrections:
            pairs = ", ".join(f"{got} <- {src}" for got, src in fixes)
            print(f"  {str(session.get('qa_id'))[:8]}  {pairs}   \"{' '.join(body.split()[:8])}...\"")

    if noted:
        print(f"\nReported, not failed — {len(noted)} answer(s):")
        for session, notes in noted:
            print(f"  {session.get('qa_id')}  {_short(session.get('question'))}")
            for note in notes:
                print(f"      - {note}")
            if args.explain:
                citations = session.get("citations") or []
                for line in explain_quotes(str(session.get("answer") or ""),
                                           [passage_text(c) for c in citations]):
                    print(f"        {line}")

    if failures:
        print(f"\nFAIL — {len(failures)} answer(s):")
        for session, problems in failures:
            print(f"  {session.get('qa_id')}  {_short(session.get('question'))}")
            for problem in problems:
                print(f"      - {problem}")
        failed = True

    if failed:
        return 1
    print("\nOK — every reference links to its citation list, no reference lists. "
          "Uncited answers and unverified quotations are reported above.")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
