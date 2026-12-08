"""Pure checks in utils/scripts/citation_compliance_check.py."""

import importlib.util
from pathlib import Path

_PATH = Path(__file__).resolve().parents[3] / "utils" / "scripts" / "citation_compliance_check.py"
_spec = importlib.util.spec_from_file_location("citation_compliance_check", _PATH)
check = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(check)

DOCS = [f"Document {i} text." for i in range(1, 21)]


def test_expand_matches_frontend_forms():
    assert check.expand_cite_numbers("3") == [3]
    assert check.expand_cite_numbers("3, 7") == [3, 7]
    assert check.expand_cite_numbers("3-5") == [3, 4, 5]
    assert check.expand_cite_numbers("3–5") == [3, 4, 5]
    assert check.expand_cite_numbers("5-3") == []


def test_compliant_answer():
    r = check.check_answer("Members objected [3]. Others agreed [3][7], [9-10].", DOCS)
    assert r["problems"] == []
    assert r["references"] == 4
    assert r["cited"] == {3, 7, 9, 10}


def test_uncited_answer_fails():
    r = check.check_answer("No citations here.", DOCS)
    assert r["problems"] == [] and r["reported"] == ["no in-text citation"]


def test_out_of_range_reference_fails():
    r = check.check_answer("Cited [2] and [25].", DOCS)
    assert any("[25]" in p for p in r["problems"])
    assert r["references"] == 1


def test_mixed_group_with_bad_number_fails():
    # The frontend leaves the whole group as text, so none of it links.
    r = check.check_answer("See [3, 25].", DOCS)
    assert any("[3, 25]" in p for p in r["problems"]) and "no in-text citation" in r["reported"]


def test_year_is_not_a_reference():
    assert check.check_answer("In [1901] it passed [1].", DOCS)["problems"] == []


def test_reference_heading_fails():
    answer = "A claim [1].\n\n## References\n\n1. Hansard"
    assert "self-written reference list" in check.check_answer(answer, DOCS)["problems"]


def test_reference_entries_fail():
    answer = "A claim [1].\n\n[1] Hansard, 1901\n[2] Hansard, 1901"
    assert "self-written reference list" in check.check_answer(answer, DOCS)["problems"]


def test_line_opening_with_one_citation_is_fine():
    assert check.check_answer("Intro [1].\n[2] is also relevant to this.", DOCS)["problems"] == []


# Quotations

SOURCE = ("Mr. BARTON said the Government would intro-\nduce a measure to restrict "
          "the immigration of coloured races, and that it would do so this session.")


def _docs_with(text, at=3):
    docs = list(DOCS)
    docs[at - 1] = text
    return docs


def test_exact_quote_verified_despite_case_punctuation_and_hyphenation():
    answer = 'Barton promised "a measure to restrict the immigration of coloured races" [3].'
    r = check.check_answer(answer, _docs_with(SOURCE))
    assert r["problems"] == []
    assert r["quotes"]["matched"] == 1


def test_curly_quotes_and_ellipsis_verified():
    answer = "He said the Government “would introduce a measure … this session” [3]."
    r = check.check_answer(answer, _docs_with(SOURCE))
    assert r["problems"] == []
    assert r["quotes"]["matched"] == 1


def test_reworded_quote_fails():
    answer = 'Barton promised "a bill to limit coloured immigration" [3].'
    r = check.check_answer(answer, _docs_with(SOURCE))
    assert any("not in any listed document" in p for p in r["reported"]) and r["problems"] == []


def test_wrong_number_names_the_right_document():
    answer = 'Barton promised "a measure to restrict the immigration of coloured races" [4].'
    r = check.check_answer(answer, _docs_with(SOURCE))
    assert any("found in [3]" in p for p in r["reported"])


def test_quote_matching_either_document_in_group_passes():
    answer = 'Barton promised "a measure to restrict the immigration" [2][3].'
    assert check.check_answer(answer, _docs_with(SOURCE))["problems"] == []


def test_citation_later_in_clause_is_attached():
    answer = 'Barton promised "a measure to restrict the immigration," he told the House [3].'
    assert check.check_answer(answer, _docs_with(SOURCE))["quotes"]["matched"] == 1


def test_short_scare_quotes_are_ignored():
    r = check.check_answer('The so-called "White Australia" policy was debated [3].', _docs_with(SOURCE))
    assert r["problems"] == []
    assert r["quotes"] == {"matched": 0, "uncited": 0, "mismatched": [], "rejected": [], "corrected": []}


def test_uncited_quote_is_counted_not_failed():
    answer = 'Barton promised "a measure to restrict the immigration".\n\nLater [3].'
    r = check.check_answer(answer, _docs_with(SOURCE))
    assert r["problems"] == []
    assert r["quotes"]["uncited"] == 1


def test_passage_text_prefers_the_full_passage():
    # Stored citations carry a ~300-char `text` excerpt; quotes must be checked
    # against the whole chunk the model saw.
    c = {"text": "short excerpt", "quote": "short excerpt", "full_content": "short excerpt and the quoted words"}
    assert check.passage_text(c) == "short excerpt and the quoted words"
    assert check.passage_text({"text": "only text"}) == "only text"


def test_explain_shows_closest_passage_for_reworded_quote():
    docs = ["He said that the ghost of federation has been laid to rest at last."]
    answer = 'Members argued "the spectre of federation has been laid" [1].'
    lines = check.explain_quotes(answer, docs)
    assert lines[0].startswith('quotation: "the spectre of federation has been laid"')
    assert "closest in [1]" in lines[1] and "the ghost of federation" in lines[1]
    assert float(lines[1].split("(")[1].split(")")[0]) > 0.8


def test_explain_is_empty_when_quotes_verify():
    docs = ["the ghost of federation has been laid to rest"]
    assert check.explain_quotes('"the ghost of federation has been" [1]', docs) == []


def test_ocr_corrected_quote_verifies_and_is_listed():
    docs = ["The Imperial Statute of IS72 (on its very forefront) has the charge perpetuated "
            "that it was by reason of the criminal offences committed upon the Pacific Islanders."]
    answer = ('He noted "the Imperial Statute of 1872 (on its very forefront) has the charge '
              'perpetuated" [1].')
    r = check.check_answer(answer, docs)
    assert r["problems"] == []
    assert r["quotes"]["matched"] == 1
    assert r["quotes"]["corrected"][0][1] == [("1872", "is72")]


def test_macron_matches_plain_source():
    docs = ["Maori matters, Maori lands, and Maori affairs, the European members said"]
    r = check.check_answer('"Māori matters, Māori lands, and Māori affairs" [1]', docs)
    assert r["problems"] == [] and r["quotes"]["corrected"] == []


def test_reworded_quote_still_fails():
    docs = ["the ghost of federation has been laid to rest at last by this House"]
    # a word added, and a word changed beyond OCR distance
    for quote in ("the ghost of federation has now been laid to rest",
                  "the spectre of federation has been laid to rest"):
        r = check.check_answer(f'"{quote}" [1]', docs)
        assert r["quotes"]["mismatched"], quote


def test_too_many_corrections_fail():
    docs = ["tbe ghost of fedcration has bcen laid to rest"]
    r = check.check_answer('"the ghost of federation has been laid to rest" [1]', docs)
    assert r["quotes"]["mismatched"]
