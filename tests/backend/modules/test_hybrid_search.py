import os
import subprocess
import sys
from pathlib import Path

from backend.modules.hybrid_search import rrf_merge

REPO = Path(__file__).resolve().parents[3]


def test_tied_scores_break_by_best_rank_then_id():
    # b (dense 1 only) and y (lexical 1 only) tie, as do c and z
    dense = [("a", 0), ("b", 0), ("c", 0)]
    lexical = [("a", 0), ("y", 0), ("z", 0)]
    assert rrf_merge(dense, lexical, top_k=5) == ["a", "b", "y", "c", "z"]


def test_order_does_not_depend_on_hash_seed():
    # Set iteration order of strings changes with PYTHONHASHSEED
    code = (
        "from backend.modules.hybrid_search import rrf_merge;"
        "d=[(f'd{i}',0) for i in range(40)];l=[(f'l{i}',0) for i in range(40)];"
        "print(rrf_merge(d,l,top_k=40))"
    )
    outputs = {
        subprocess.run([sys.executable, "-c", code], cwd=REPO, capture_output=True, text=True, check=True,
                       env={**os.environ, "PYTHONHASHSEED": seed}).stdout
        for seed in ("1", "2", "3", "4")
    }
    assert len(outputs) == 1
