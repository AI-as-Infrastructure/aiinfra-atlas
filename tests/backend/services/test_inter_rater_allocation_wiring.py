"""
Wiring tests for get_sessions_for_inter_rating.

Covers the seams between the study pool, the shared pool cache, per-user
filtering and cohort assignment — the parts simulating the allocator alone
cannot check.

Phoenix, the annotations cache and Redis are replaced with stub modules, so
these run without the Phoenix package installed.
"""

import json
import os
import sys
import types
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock

import pytest

POOL_SIZE = 8
N_RATERS = 4
PER_USER = 4
MAX_RATINGS = 2  # 8 x 2 = 16 = 4 x 4, an exactly saturated design
SEEDED_AT = "2026-10-29T22:31:33+00:00"


def _pool(author=None, extra=None):
    sessions = [
        {
            "span_id": f"span_{i:03d}",
            "qa_id": f"seed-{i}",
            "session_id": f"s{i}",
            "original_user_id": author if i == 0 else None,
        }
        for i in range(POOL_SIZE)
    ]
    return sessions + (extra or [])


def _stub(monkeypatch, name, **attrs):
    module = types.ModuleType(name)
    for key, value in attrs.items():
        setattr(module, key, value)
    monkeypatch.setitem(sys.modules, name, module)
    return module


class _PoolSnapshotRegistry:
    def __init__(self):
        self.snapshot = None
        self.publish_count = 0

    def lock_wait_seconds(self):
        return 30

    async def get(self, _project_name):
        return self.snapshot

    async def publish(self, _project_name, snapshot_id, span_ids):
        self.publish_count += 1
        self.snapshot = {
            "snapshot_id": snapshot_id,
            "span_ids": list(span_ids),
        }

    @asynccontextmanager
    async def refresh_lock(self, _project_name):
        yield


@pytest.fixture
def wired(monkeypatch, tmp_path):
    monkeypatch.setenv("INTER_RATER_ENABLED", "true")
    monkeypatch.setenv("INTER_RATER_PROJECT", "test-project")
    monkeypatch.setenv("PHOENIX_PROJECT_NAME", "test-project")
    monkeypatch.setenv("REDIS_URL", "redis://localhost:6379/1")
    monkeypatch.setenv("INTER_RATER_MAX_RATINGS", str(MAX_RATINGS))
    monkeypatch.setenv("INTER_RATER_REVIEWERS", str(N_RATERS))
    monkeypatch.setenv("INTER_RATER_SESSIONS_PER_USER", str(PER_USER))

    manifest = tmp_path / "seed_pool.json"
    manifest.write_text(json.dumps({
        "project": "test-project",
        "created": SEEDED_AT,
        "qa_ids": [f"seed-{i}" for i in range(POOL_SIZE)],
    }))
    monkeypatch.setenv("INTER_RATER_POOL_MANIFEST", str(manifest))

    query = AsyncMock(return_value=_pool(author="anon_0"))
    _stub(
        monkeypatch,
        "backend.services.phoenix_client",
        phoenix_client=types.SimpleNamespace(query_spans_for_inter_rating=query),
    )
    _stub(
        monkeypatch,
        "backend.services.annotations_cache",
        annotations_cache=types.SimpleNamespace(
            check_user_already_rated=lambda span_id, user_id: False,
            get_inter_rater_count=lambda span_id: 0,
            get_user_inter_rater_count=lambda user_id, span_ids=None: 0,
        ),
    )
    slots: dict = {}
    _stub(
        monkeypatch,
        "backend.services.inter_rater_cohort",
        inter_rater_cohort_registry=types.SimpleNamespace(
            get_slot=AsyncMock(
                side_effect=lambda project, key, user, count: slots.setdefault(user, len(slots))
            )
        ),
    )
    _stub(
        monkeypatch,
        "backend.services.inter_rater_pool_snapshot",
        inter_rater_pool_snapshot_registry=_PoolSnapshotRegistry(),
    )

    from backend.services import inter_rater_pool as pool_module
    from backend.services.inter_rater_service import InterRaterService

    monkeypatch.setattr(pool_module, "inter_rater_pool", pool_module.InterRaterPool())

    return InterRaterService(), query


async def test_pool_is_fetched_once_and_shared(wired):
    """The Phoenix query is the expensive step; it must not repeat per reviewer."""
    service, query = wired

    for slot in range(N_RATERS):
        await service.get_sessions_for_inter_rating(f"anon_{slot}")

    assert query.await_count == 1


async def test_read_only_allocation_does_not_publish_shared_snapshot(wired):
    service, _ = wired
    registry = sys.modules[
        "backend.services.inter_rater_pool_snapshot"
    ].inter_rater_pool_snapshot_registry
    registry.publish_count = 0

    await service.get_sessions_for_inter_rating(
        "anon_1",
        publish_shared=False,
    )

    assert registry.publish_count == 0


async def test_submission_membership_uses_cross_worker_shared_snapshot(wired):
    service, query = wired
    from backend.services.inter_rater_service import InterRaterService

    await service.get_sessions_for_inter_rating("anon_1")
    query.reset_mock()

    other_worker = InterRaterService()
    span_ids = await other_worker.span_ids_in_current_pool()

    assert span_ids == {session["span_id"] for session in _pool(author="anon_0")}
    query.assert_not_awaited()


async def test_missing_shared_snapshot_refreshes_without_citations(wired):
    service, query = wired
    registry = sys.modules[
        "backend.services.inter_rater_pool_snapshot"
    ].inter_rater_pool_snapshot_registry
    registry.snapshot = None
    registry.publish_count = 0
    query.reset_mock()

    span_ids = await service.span_ids_in_current_pool()

    assert span_ids == {session["span_id"] for session in _pool(author="anon_0")}
    assert query.await_args.kwargs["include_citations"] is False
    assert registry.snapshot["span_ids"] == sorted(span_ids)
    assert registry.publish_count == 1


async def test_citation_variants_share_one_membership_snapshot(wired):
    service, _ = wired

    with_citations, _, with_snapshot = await service._get_pool(
        include_citations=True,
        force_refresh=True,
    )
    without_citations, _, without_snapshot = await service._get_pool(
        include_citations=False,
        force_refresh=True,
    )

    assert with_snapshot == without_snapshot
    assert {session["span_id"] for session in with_citations} == {
        session["span_id"] for session in without_citations
    }


async def test_current_pool_refreshes_a_stale_local_variant(wired):
    service, query = wired
    registry = sys.modules[
        "backend.services.inter_rater_pool_snapshot"
    ].inter_rater_pool_snapshot_registry
    current_sessions = _pool(author="anon_0")
    stale_sessions = [
        {**session, "span_id": f"old-{session['span_id']}"}
        for session in current_sessions
    ]
    service._pool_cache["pool_test-project_False"] = {
        "sessions": stale_sessions,
        "fingerprint": "stale",
        "snapshot_id": service._allocation_snapshot_id(stale_sessions),
        "timestamp": 10**12,
    }
    registry.snapshot = {
        "snapshot_id": service._allocation_snapshot_id(current_sessions),
        "span_ids": [session["span_id"] for session in current_sessions],
    }
    query.reset_mock()

    sessions, _, snapshot_id = await service.get_current_pool(False)

    assert {session["span_id"] for session in sessions} == {
        session["span_id"] for session in current_sessions
    }
    assert snapshot_id == registry.snapshot["snapshot_id"]
    assert query.await_count == 1


async def test_author_id_never_reaches_the_caller(wired):
    service, _ = wired

    sessions = await service.get_sessions_for_inter_rating("anon_1")

    assert sessions
    assert all("original_user_id" not in s for s in sessions)


async def test_shared_pool_is_not_corrupted_by_per_user_filtering(wired):
    """
    anon_0 authored span_000 and must not be offered it, but the cached pool
    is shared — the exclusion must not remove it for everyone else.
    """
    service, _ = wired

    own = {s["span_id"] for s in await service.get_sessions_for_inter_rating("anon_0")}
    others = set()
    for slot in range(1, N_RATERS):
        others |= {s["span_id"] for s in await service.get_sessions_for_inter_rating(f"anon_{slot}")}

    assert "span_000" not in own
    assert "span_000" in others


async def test_organic_sessions_are_kept_out_of_the_study(wired):
    service, query = wired
    query.return_value = _pool(
        extra=[{"span_id": "span_organic", "qa_id": "organic-1",
                "session_id": "so", "original_user_id": None}]
    )

    sessions = await service.get_sessions_for_inter_rating("anon_1")

    assert "span_organic" not in {s["span_id"] for s in sessions}


async def test_quota_respected_and_counts_annotated(wired):
    service, _ = wired

    sessions = await service.get_sessions_for_inter_rating("anon_1")

    assert 0 < len(sessions) <= PER_USER
    assert all(s["inter_rater_count"] == 0 for s in sessions)


async def test_prior_pool_ratings_do_not_consume_current_study_quota(wired):
    """Quota must be scoped to the active manifest when a cohort is replaced."""
    service, _ = wired
    annotations_cache = sys.modules[
        "backend.services.annotations_cache"
    ].annotations_cache
    scopes = []

    def completed_count(user_id, span_ids=None):
        scopes.append(span_ids)
        # Simulate a reviewer who exhausted a previous pool. A project-wide
        # lookup would block them; the new pool itself has no completed work.
        return PER_USER if span_ids is None else 0

    annotations_cache.get_user_inter_rater_count = completed_count

    sessions = await service.get_sessions_for_inter_rating("returning-reviewer")

    assert len(sessions) == PER_USER
    assert scopes == [{f"span_{i:03d}" for i in range(POOL_SIZE)}]


async def test_stats_report_completion_for_current_study_only(wired):
    service, _ = wired
    annotations_cache = sys.modules[
        "backend.services.annotations_cache"
    ].annotations_cache
    scopes = []

    def completed_count(user_id, span_ids=None):
        scopes.append(span_ids)
        return PER_USER if span_ids is None else 1

    annotations_cache.get_user_inter_rater_count = completed_count

    stats = await service.get_inter_rater_stats("returning-reviewer")

    assert stats["completed_sessions"] == 1
    assert scopes
    assert all(scope == {f"span_{i:03d}" for i in range(POOL_SIZE)} for scope in scopes)


async def test_saturated_design_covers_every_prompt_exactly(wired):
    """End-to-end: the wired path must reproduce the saturated assignment."""
    from collections import Counter

    service, query = wired
    query.return_value = _pool()  # nobody authored anything, as with a seeded pool

    covered = Counter()
    for slot in range(N_RATERS):
        for session in await service.get_sessions_for_inter_rating(f"anon_{slot}"):
            covered[session["span_id"]] += 1

    assert len(covered) == POOL_SIZE
    assert set(covered.values()) == {MAX_RATINGS}


# --------------------------------------------------------------------------
# Failure paths for the cached pool.
# --------------------------------------------------------------------------


async def test_cached_pool_and_fingerprint_stay_paired_across_a_reseed(wired, tmp_path, monkeypatch):
    """
    A re-seed must not hand reviewers a new cohort's slot over the old cohort's
    prompts. The fingerprint is read with the pool, so while the cached pool is
    the old one the cohort key must be the old one too.
    """
    service, query = wired
    from backend.services import inter_rater_pool as pool_module

    before_sessions, before_fp, _ = await service._get_pool(True)

    # Re-seed: same path, new qa_ids, new mtime.
    manifest = tmp_path / "seed_pool.json"
    manifest.write_text(json.dumps({"qa_ids": [f"reseeded-{i}" for i in range(POOL_SIZE)]}))
    # InterRaterPool.load invalidates on st_mtime_ns. Two writes inside the
    # filesystem's mtime resolution can share a timestamp, which would leave the
    # manifest cache warm and make the control assertion below vacuous. A real
    # re-seed lands later than the first write, so say so explicitly.
    stamp = os.stat(manifest).st_mtime_ns + 1_000_000_000
    os.utime(manifest, ns=(stamp, stamp))

    cached_sessions, cached_fp, _ = await service._get_pool(True)

    assert cached_sessions is before_sessions
    assert cached_fp == before_fp, "fingerprint advanced while the pool was still cached"
    # The manifest itself has moved on, proving the pairing is what protects us.
    assert pool_module.inter_rater_pool.fingerprint() != before_fp


async def test_shrunken_pool_fails_instead_of_silently_unbalancing(wired):
    """
    A pool that no longer satisfies the capacity equation must raise. Falling
    back to unbalanced ranking would under-rate part of the pool invisibly.
    """
    service, query = wired
    query.return_value = _pool()[:-1]  # one prompt failed to seed

    with pytest.raises(ValueError, match="does not match the configured design"):
        await service.get_sessions_for_inter_rating("anon_1")


async def test_capacity_guard_only_applies_in_study_mode(wired, monkeypatch):
    """Without a manifest, ad-hoc inter-rating uses whatever is in the project."""
    service, query = wired
    monkeypatch.delenv("INTER_RATER_POOL_MANIFEST")
    query.return_value = _pool()[:-1]

    sessions = await service.get_sessions_for_inter_rating("anon_1")

    assert isinstance(sessions, list)


async def test_configured_missing_pool_fails_with_normal_chat_ui(
    wired, monkeypatch, tmp_path
):
    """A configured study remains fail-closed when default_ui is false."""
    service, query = wired
    monkeypatch.setenv(
        "INTER_RATER_POOL_MANIFEST", str(tmp_path / "absent.json")
    )
    query.return_value = _pool()[:-1]

    with pytest.raises(ValueError, match="to be readable"):
        await service.get_sessions_for_inter_rating("anon_1")


async def test_study_pool_query_is_bounded_by_seeding_not_age(wired):
    """
    A pool seeded more than 30 days before the session must still load, and
    organic traffic in the same project must not push seeded spans out before
    restriction. Regression: the query used a 30-day window and kept only the
    newest sessions_per_user * 10 spans.
    """
    from datetime import datetime
    from backend.services.inter_rater_service import SEEDING_MARGIN

    service, query = wired
    await service.get_sessions_for_inter_rating("anon_0")

    kwargs = query.await_args.kwargs
    assert kwargs["limit"] is None
    assert kwargs["since"] == datetime.fromisoformat(SEEDED_AT) - SEEDING_MARGIN


async def test_study_pool_survives_organic_traffic(wired):
    service, query = wired
    organic = [
        {"span_id": f"organic_{i}", "qa_id": f"organic-{i}", "session_id": f"o{i}",
         "original_user_id": None}
        for i in range(500)
    ]
    query.return_value = organic + _pool()

    sessions = await service.get_sessions_for_inter_rating("anon_0")

    assert len(sessions) == PER_USER
    assert all(s["qa_id"].startswith("seed-") for s in sessions)


async def test_manifest_without_created_fails_loudly(wired, monkeypatch):
    service, _ = wired
    path = os.environ["INTER_RATER_POOL_MANIFEST"]
    with open(path) as handle:
        manifest = json.load(handle)
    del manifest["created"]
    with open(path, "w") as handle:
        json.dump(manifest, handle)

    with pytest.raises(ValueError, match="created"):
        await service.get_sessions_for_inter_rating("anon_0")
