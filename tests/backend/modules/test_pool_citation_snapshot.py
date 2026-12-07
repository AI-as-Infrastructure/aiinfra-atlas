"""Pure checks in utils/scripts/pool_citation_snapshot.py."""

import importlib.util
from pathlib import Path

_PATH = Path(__file__).resolve().parents[3] / "utils" / "scripts" / "pool_citation_snapshot.py"
_spec = importlib.util.spec_from_file_location("pool_citation_snapshot", _PATH)
snap = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(snap)


def _e(sha, date="Melbourne, 1st August, 1901"):
    return {"sha": sha, "date": date}


def test_entry_hashes_text_and_keeps_date_only():
    entry = snap.citation_entry({"text": "passage", "metadata": {"date": "d", "title": "t"}})
    assert set(entry) == {"sha", "date"}
    assert entry["date"] == "d"
    assert len(entry["sha"]) == 16


def test_off_year_flags_the_79_shapes():
    entries = [_e("a"), _e("b", "Wellington, 14th October, 1895"), _e("c", "Tuesday, 3rd July, 1501"),
               _e("d", "Unknown Date")]
    assert [e["sha"] for e in snap.off_year(entries, "1901")] == ["b", "c"]


def test_compare_classifies_each_prompt():
    baseline = {"q1": [_e("a"), _e("b")], "q2": [_e("a"), _e("b")], "q3": [_e("a")], "q4": [_e("a")]}
    current = {"q1": [_e("a"), _e("b")], "q2": [_e("b"), _e("a")], "q3": [_e("z")], "q5": [_e("a")]}
    r = snap.compare(baseline, current)
    assert r == {"identical": ["q1"], "reordered": ["q2"], "changed": ["q3"],
                 "missing": ["q4"], "added": ["q5"]}


def test_question_key_ignores_whitespace():
    assert snap._question_key("  What  did\nBarton say? ") == "What did Barton say?"
