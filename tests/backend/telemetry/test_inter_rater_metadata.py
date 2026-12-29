"""
Unit tests for Issue #76: inter-rater metadata on fault tags, Additional Comments,
and all 10 per-scale comment annotations, plus baseline backward compatibility
and AnnotationsCache integration.
"""

import httpx
import pytest

from backend.services.annotations_cache import AnnotationsCache
from backend.telemetry import feedback


SCALE_COMMENT_FIELDS = {
    "factual_accuracy_comments": "Factual Accuracy Comment",
    "corpus_fidelity_comments": "Corpus Fidelity Comment",
    "analysis_quality_comments": "Analysis Quality Comment",
    "relevance_comments": "Relevance Comment",
    "difficulty_comments": "Difficulty Comment",
    "clarity_comments": "Clarity Comment",
    "citation_quality_comments": "Citation Quality Comment",
    "coherence_comments": "Coherence Comment",
    "uncertainty_comments": "Uncertainty Comment",
    "historical_contextualisation_comments": "Historical Contextualisation Comment",
}

SPAN_ID = "1f2e3d4c5b6a7980"


class _Response:
    def __init__(self, status_code: int = 200):
        self.status_code = status_code


@pytest.fixture
def captured_annotations(monkeypatch):
    """Capture annotation payloads sent by submit_span_annotation without HTTP I/O."""
    monkeypatch.setenv("PHOENIX_COLLECTOR_ENDPOINT", "http://127.0.0.1:6006")
    monkeypatch.setenv("PHOENIX_API_KEY", "test-key")

    captured = []

    class _FakeClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        async def post(self, url, **kwargs):
            captured.append(kwargs["json"]["data"])
            return _Response(200)

    monkeypatch.setattr(httpx, "AsyncClient", _FakeClient)

    from backend.services import annotations_cache as cache_module

    monkeypatch.setattr(
        cache_module.annotations_cache,
        "get_inter_rater_count",
        lambda _span_id: 1,
    )
    return captured


def _full_12_type_payload(**extra):
    payload = {
        "faults": {
            "hallucination": True,
            "harmful_handling": True,
            "off_topic": False,
        },
        "additional_comments": "Overall extended review note",
        **{
            field: f"Rationale for {field}"
            for field in SCALE_COMMENT_FIELDS
        },
    }
    payload.update(extra)
    return payload


@pytest.mark.asyncio
async def test_inter_rater_all_12_annotation_types_carry_full_metadata(
    captured_annotations,
):
    feedback_data = _full_12_type_payload(
        is_inter_rater=True,
        original_span_id=SPAN_ID,
        rater_id="rater-alice",
        corpus_fidelity=2,
        faults_rationale="Invented parliamentary date",
    )

    ok = await feedback.submit_span_annotation(SPAN_ID, feedback_data, qa_id="qa-42")

    assert ok is True
    assert len(captured_annotations) == 1
    annotations = captured_annotations[0]
    by_name = {ann["name"]: ann for ann in annotations}

    expected_names = {
        "[inter-rating-2] Corpus Fidelity",
        "[inter-rating-2] Fault: Hallucination",
        "[inter-rating-2] Fault: Harmful Handling",
        "[inter-rating-2] Additional Comments",
        "[inter-rating-2] Fault Rationale",
        *{
            f"[inter-rating-2] {label}"
            for label in SCALE_COMMENT_FIELDS.values()
        },
    }
    assert set(by_name) == expected_names

    # Every emitted annotation carries consistent inter-rater attribution metadata.
    for name, ann in by_name.items():
        meta = ann["metadata"]
        assert meta["is_inter_rater"] is True, name
        assert meta["rater_id"] == "rater-alice", name
        assert meta["original_span_id"] == SPAN_ID, name
        assert meta["inter_rater_number"] == 2, name
        assert meta["feedback_type"] == "inter_rater", name
        assert meta["qa_id"] == "qa-42", name
        assert isinstance(meta["inter_rater_timestamp"], str) and meta["inter_rater_timestamp"], name

    # Type-specific metadata keys are preserved on fault tags.
    assert by_name["[inter-rating-2] Fault: Hallucination"]["metadata"]["fault_type"] == "hallucination"
    assert by_name["[inter-rating-2] Fault: Harmful Handling"]["metadata"]["fault_type"] == "harmful_handling"

    # Additional Comments and all 10 per-scale comments preserve their payloads.
    additional = by_name["[inter-rating-2] Additional Comments"]
    assert additional["result"]["label"] == "additional_feedback"
    assert additional["result"]["explanation"] == "Overall extended review note"

    for field, label in SCALE_COMMENT_FIELDS.items():
        ann = by_name[f"[inter-rating-2] {label}"]
        assert ann["result"]["label"] == field
        assert ann["result"]["explanation"] == f"Rationale for {field}"


@pytest.mark.asyncio
async def test_inter_rater_without_qa_id_omits_qa_id_key(captured_annotations):
    feedback_data = {
        "is_inter_rater": True,
        "original_span_id": SPAN_ID,
        "rater_id": "rater-bob",
        "faults": {"hallucination": True},
        "additional_comments": "No qa_id note",
        "coherence_comments": "Logic breaks in paragraph 2",
    }

    ok = await feedback.submit_span_annotation(SPAN_ID, feedback_data, qa_id=None)

    assert ok is True
    annotations = captured_annotations[0]
    assert len(annotations) == 3

    for ann in annotations:
        meta = ann["metadata"]
        assert "qa_id" not in meta
        assert meta["is_inter_rater"] is True
        assert meta["rater_id"] == "rater-bob"
        assert meta["original_span_id"] == SPAN_ID
        assert meta["inter_rater_number"] == 2
        assert meta["feedback_type"] == "inter_rater"

    fault_ann = next(a for a in annotations if "Fault:" in a["name"])
    assert fault_ann["metadata"]["fault_type"] == "hallucination"


@pytest.mark.asyncio
async def test_baseline_all_12_annotation_types_never_set_inter_rater_flags(
    captured_annotations,
):
    feedback_data = _full_12_type_payload(user_id="anon-user-1")

    ok = await feedback.submit_span_annotation(SPAN_ID, feedback_data, qa_id="qa-99")

    assert ok is True
    assert len(captured_annotations) == 1
    annotations = captured_annotations[0]
    by_name = {ann["name"]: ann for ann in annotations}

    expected_names = {
        "Fault: Hallucination",
        "Fault: Harmful Handling",
        "Additional Comments",
        *SCALE_COMMENT_FIELDS.values(),
    }
    assert set(by_name) == expected_names

    for name, ann in by_name.items():
        meta = ann["metadata"]
        assert "is_inter_rater" not in meta, name
        assert "rater_id" not in meta, name
        assert "original_span_id" not in meta, name
        assert "inter_rater_number" not in meta, name
        assert meta["qa_id"] == "qa-99", name
        assert meta["user_id"] == "anon-user-1", name

    # Fault tags retain fault_type and baseline feedback_type.
    assert by_name["Fault: Hallucination"]["metadata"]["fault_type"] == "hallucination"
    assert by_name["Fault: Hallucination"]["metadata"]["feedback_type"] == "original"
    assert by_name["Fault: Harmful Handling"]["metadata"]["fault_type"] == "harmful_handling"
    assert by_name["Fault: Harmful Handling"]["metadata"]["feedback_type"] == "original"

    # Additional Comments retains feedback_type="extended" for baseline submissions.
    assert by_name["Additional Comments"]["metadata"]["feedback_type"] == "extended"

    # All 10 per-scale comments carry baseline feedback_type="original".
    for label in SCALE_COMMENT_FIELDS.values():
        assert by_name[label]["metadata"]["feedback_type"] == "original"


@pytest.mark.asyncio
async def test_baseline_without_qa_id_or_user_id_keeps_minimal_metadata(
    captured_annotations,
):
    feedback_data = {
        "faults": {"harmful_handling": True},
        "additional_comments": "Plain note",
        "clarity_comments": "Clear summary",
    }

    ok = await feedback.submit_span_annotation(SPAN_ID, feedback_data, qa_id=None)

    assert ok is True
    by_name = {ann["name"]: ann for ann in captured_annotations[0]}

    assert by_name["Fault: Harmful Handling"]["metadata"] == {
        "feedback_type": "original",
        "fault_type": "harmful_handling",
    }
    assert by_name["Additional Comments"]["metadata"] == {
        "feedback_type": "extended",
    }
    assert by_name["Clarity Comment"]["metadata"] == {
        "feedback_type": "original",
    }


@pytest.mark.asyncio
async def test_incomplete_inter_rater_payload_falls_back_to_baseline_metadata(
    captured_annotations,
):
    """is_inter_rater=True without rater_id/original_span_id must not tag as inter-rater."""
    feedback_data = {
        "is_inter_rater": True,
        "original_span_id": SPAN_ID,
        # rater_id intentionally omitted
        "faults": {"hallucination": True},
        "additional_comments": "Missing rater_id",
        "relevance_comments": "Still baseline",
    }

    ok = await feedback.submit_span_annotation(SPAN_ID, feedback_data, qa_id="qa-7")

    assert ok is True
    by_name = {ann["name"]: ann for ann in captured_annotations[0]}
    assert set(by_name) == {
        "Fault: Hallucination",
        "Additional Comments",
        "Relevance Comment",
    }
    for name, ann in by_name.items():
        meta = ann["metadata"]
        assert "is_inter_rater" not in meta, name
        assert "rater_id" not in meta, name
    assert by_name["Fault: Hallucination"]["metadata"] == {
        "qa_id": "qa-7",
        "feedback_type": "original",
        "fault_type": "hallucination",
    }
    assert by_name["Additional Comments"]["metadata"] == {
        "qa_id": "qa-7",
        "feedback_type": "extended",
    }
    assert by_name["Relevance Comment"]["metadata"] == {
        "qa_id": "qa-7",
        "feedback_type": "original",
    }


@pytest.mark.asyncio
async def test_emitted_inter_rater_and_baseline_annotations_work_with_annotations_cache(
    captured_annotations, monkeypatch
):
    monkeypatch.setenv("INTER_RATER_PROJECT", "test-project")

    # 1. Inter-rater submission (including all 6 rubric comments, faults, additional comments)
    ir_payload = {
        "is_inter_rater": True,
        "original_span_id": SPAN_ID,
        "rater_id": "rater-alice",
        "corpus_fidelity": 2,
        "coherence": 5,
        "corpus_fidelity_comments": "Claim unsupported by Hansard excerpt",
        "coherence_comments": "Well-structured argument",
        "faults": {"hallucination": True},
        "faults_rationale": "Fabricated debate reference",
        "additional_comments": "Needs stronger citation discipline",
    }
    assert await feedback.submit_span_annotation(SPAN_ID, ir_payload, qa_id="qa-1") is True
    ir_annotations = captured_annotations[-1]

    cache = AnnotationsCache()
    cache._by_span[SPAN_ID] = ir_annotations

    assert cache.has_user_feedback(SPAN_ID) is False
    assert cache.get_user_feedback(SPAN_ID) == {}
    assert cache.get_inter_rater_raters(SPAN_ID) == {"rater-alice"}
    assert cache.get_inter_rater_count(SPAN_ID) == 1
    assert cache.check_user_already_rated(SPAN_ID, "rater-alice") is True

    rating = cache.get_user_inter_rater_rating(SPAN_ID, "rater-alice")
    assert rating is not None
    assert rating["inter_rater_number"] == 2
    assert rating["scores"] == {"corpus_fidelity": 2, "coherence": 5}
    assert rating["rationales"] == {
        "corpus_fidelity": "Claim unsupported by Hansard excerpt",
        "coherence": "Well-structured argument",
    }
    assert rating["faults"] == ["Hallucination"]
    assert rating["faults_rationale"] == "Fabricated debate reference"
    assert rating["additional_comments"] == "Needs stronger citation discipline"

    # Even a group containing only faults/comments (no score annotations) is now attributable.
    comments_and_faults_only = [
        ann
        for ann in ir_annotations
        if ann["name"]
        in {
            "[inter-rating-2] Fault: Hallucination",
            "[inter-rating-2] Additional Comments",
            "[inter-rating-2] Corpus Fidelity Comment",
        }
    ]
    only_cache = AnnotationsCache()
    only_cache._by_span[SPAN_ID] = comments_and_faults_only
    partial_rating = only_cache.get_user_inter_rater_rating(SPAN_ID, "rater-alice")
    assert partial_rating is not None
    assert partial_rating["faults"] == ["Hallucination"]
    assert partial_rating["additional_comments"] == "Needs stronger citation discipline"
    assert partial_rating["rationales"] == {
        "corpus_fidelity": "Claim unsupported by Hansard excerpt",
    }

    # 2. Baseline (non-inter-rater) submission stays recognized as original user feedback.
    baseline_payload = {
        "user_id": "anon-user-1",
        "relevance": 4,
        "faults": {"hallucination": True},
        "additional_comments": "Helpful overall",
        "relevance_comments": "Directly answers prompt",
    }
    assert await feedback.submit_span_annotation(SPAN_ID, baseline_payload, qa_id="qa-1") is True
    baseline_annotations = captured_annotations[-1]

    baseline_cache = AnnotationsCache()
    baseline_cache._by_span[SPAN_ID] = baseline_annotations

    assert baseline_cache.has_user_feedback(SPAN_ID) is True
    user_fb = baseline_cache.get_user_feedback(SPAN_ID)
    assert user_fb["relevance"] == 4
    assert user_fb["feedback_text"] == "Helpful overall"
    assert user_fb["feedback_type"] == "extended"
    assert user_fb["qa_id"] == "qa-1"
    assert user_fb["user_id"] == "anon-user-1"
    assert baseline_cache.get_inter_rater_count(SPAN_ID) == 0
    assert baseline_cache.get_inter_rater_raters(SPAN_ID) == set()
    assert baseline_cache.get_user_inter_rater_rating(SPAN_ID, "anon-user-1") is None
