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


# Real stored shape: top-level date, `text` a ~300-char excerpt, full passage in full_content

def test_entry_uses_full_passage_and_top_level_date():
    a = {"text": "excerpt", "full_content": "excerpt and the rest of the passage", "date": "Wellington, 14th October, 1895"}
    b = {"text": "excerpt", "full_content": "excerpt but a different passage", "date": "d"}
    assert snap.citation_entry(a)["sha"] != snap.citation_entry(b)["sha"]
    assert snap.citation_entry(a)["date"] == "Wellington, 14th October, 1895"


def _backup(tmp_path, qa_ids, drop_refs=()):
    import json
    import pandas as pd

    rows = []
    for i, qa in enumerate(qa_ids):
        rows.append({"name": "com.atlas.rag.generation.response", "attributes.qa_id": qa,
                     "attributes.input.value": f"Question {i}?", "attributes.citations": None})
        if qa not in drop_refs:
            rows.append({"name": "com.atlas.rag.references", "attributes.qa_id": qa,
                         "attributes.input.value": None,
                         "attributes.citations": json.dumps([{"full_content": f"passage {i}", "date": "1901"}])})
    rows.append({"name": "com.atlas.rag.generation.response", "attributes.qa_id": "organic",
                 "attributes.input.value": "Not in the pool", "attributes.citations": None})
    parquet = tmp_path / "spans.parquet"
    pd.DataFrame(rows).to_parquet(parquet)
    manifest = tmp_path / "seed_pool.json"
    manifest.write_text(json.dumps({"project": "P", "created": "2026-10-29T22:31:33Z", "qa_ids": list(qa_ids)}))
    return str(parquet), str(manifest)


def test_read_backup_rebuilds_the_pool(tmp_path):
    parquet, manifest = _backup(tmp_path, ["a", "b"])
    _, pool = snap.read_backup(parquet, manifest)
    assert sorted(pool) == ["Question 0?", "Question 1?"]
    assert pool["Question 1?"][0]["sha"] == snap.citation_entry({"full_content": "passage 1"})["sha"]


def test_read_backup_refuses_an_incomplete_pool(tmp_path):
    import pytest

    parquet, manifest = _backup(tmp_path, ["a", "b"], drop_refs=("b",))
    with pytest.raises(SystemExit, match="1 manifest prompts"):
        snap.read_backup(parquet, manifest)
