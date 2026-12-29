"""
Async non-blocking and single-flight tests for Phoenix span queries (Issue #68).

Verifies that:
1. All synchronous `get_spans_dataframe` calls in `PhoenixAPIClient` (generation
   spans, REFERENCES citation spans, and `get_span_details`) run in worker
   threads via `asyncio.to_thread` without freezing the asyncio event loop.
2. Concurrent cold-cache misses in `InterRaterService._get_pool` coalesce into
   a single Phoenix query per cache key, release locks cleanly on error or
   cancellation, do not leak idle locks, and work across successive event loops.
"""

import asyncio
from datetime import datetime, timedelta
import json
import sys
import threading
import types
from unittest.mock import AsyncMock

import pandas as pd
import pytest

from backend.services import annotations_cache as cache_module
from backend.services import phoenix_client as client_module
from backend.services.inter_rater_service import InterRaterService


def _generation_df(n: int = 2) -> pd.DataFrame:
    now = datetime.now()
    return pd.DataFrame(
        {
            "context.span_id": [f"span_{i}" for i in range(n)],
            "start_time": [now - timedelta(minutes=i) for i in range(n)],
            "attributes.output.value": ["an answer long enough"] * n,
            "attributes.qa_id": [f"qa_{i}" for i in range(n)],
            "attributes.input.value": [f"question {i}" for i in range(n)],
            "attributes.output": [f"answer {i}" for i in range(n)],
        }
    )


def _references_df(n: int = 2) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "attributes.qa_id": [f"qa_{i}" for i in range(n)],
            "attributes.citations": [
                json.dumps([{"title": f"Citation {i}", "source": "Hansard"}])
                for i in range(n)
            ],
        }
    )


def _make_client(fake_phoenix, monkeypatch) -> client_module.PhoenixAPIClient:
    client = client_module.PhoenixAPIClient.__new__(client_module.PhoenixAPIClient)
    client.client = fake_phoenix
    client.has_phoenix_client = True
    client.project_name = "test-project"

    cache = cache_module.annotations_cache
    monkeypatch.setattr(cache, "refresh_spans", AsyncMock(return_value=True))
    monkeypatch.setattr(cache, "get_user_feedback", lambda span_id: {})
    monkeypatch.setattr(cache, "get_inter_rater_count", lambda span_id: 0)
    return client


async def _wait_for_thread_event(event: threading.Event, timeout: float = 2.0) -> None:
    deadline = asyncio.get_running_loop().time() + timeout
    while not event.is_set():
        assert asyncio.get_running_loop().time() < deadline, "worker did not enter call"
        await asyncio.sleep(0.005)


def test_phoenix_client_module_has_no_top_level_phoenix_client_import():
    """Dead module-level `from phoenix import Client` must stay removed."""
    assert not hasattr(client_module, "Client")


@pytest.mark.asyncio
async def test_generation_span_query_does_not_block_event_loop(monkeypatch):
    entered = threading.Event()
    release = threading.Event()
    worker_threads: list[int] = []
    main_thread = threading.get_ident()

    class _BlockingPhoenix:
        def get_spans_dataframe(self, filter_condition=None, **kwargs):
            worker_threads.append(threading.get_ident())
            entered.set()
            assert release.wait(timeout=5.0), "test timed out waiting to release query"
            return _generation_df(2)

    client = _make_client(_BlockingPhoenix(), monkeypatch)
    task = asyncio.create_task(
        client.query_spans_for_inter_rating(include_citations=False)
    )

    await _wait_for_thread_event(entered)

    # Event loop remains responsive while Phoenix call is blocked in worker thread.
    ticks = 0
    for _ in range(5):
        await asyncio.sleep(0)
        ticks += 1
    assert ticks == 5
    assert not task.done()
    assert worker_threads == [worker_threads[0]]
    assert worker_threads[0] != main_thread

    release.set()
    sessions = await task
    assert len(sessions) == 2


@pytest.mark.asyncio
async def test_references_span_query_does_not_block_event_loop(monkeypatch):
    refs_entered = threading.Event()
    refs_release = threading.Event()
    refs_threads: list[int] = []
    main_thread = threading.get_ident()

    class _BlockingRefsPhoenix:
        def get_spans_dataframe(self, filter_condition=None, **kwargs):
            if filter_condition and "com.atlas.rag.references" in filter_condition:
                refs_threads.append(threading.get_ident())
                refs_entered.set()
                assert refs_release.wait(timeout=5.0), "refs query release timed out"
                return _references_df(2)
            return _generation_df(2)

    client = _make_client(_BlockingRefsPhoenix(), monkeypatch)
    task = asyncio.create_task(
        client.query_spans_for_inter_rating(include_citations=True)
    )

    await _wait_for_thread_event(refs_entered)

    ticks = 0
    for _ in range(5):
        await asyncio.sleep(0)
        ticks += 1
    assert ticks == 5
    assert not task.done()
    assert len(refs_threads) == 1
    assert refs_threads[0] != main_thread

    refs_release.set()
    sessions = await task
    assert len(sessions) == 2
    assert all(session["citations"] for session in sessions)


@pytest.mark.asyncio
async def test_get_span_details_does_not_block_event_loop(monkeypatch):
    entered = threading.Event()
    release = threading.Event()
    worker_threads: list[int] = []
    main_thread = threading.get_ident()

    class _BlockingDetailsPhoenix:
        def get_spans_dataframe(self, **kwargs):
            worker_threads.append(threading.get_ident())
            entered.set()
            assert release.wait(timeout=5.0), "span details release timed out"
            return _generation_df(1)

    client = _make_client(_BlockingDetailsPhoenix(), monkeypatch)
    task = asyncio.create_task(client.get_span_details("span_0"))

    await _wait_for_thread_event(entered)

    ticks = 0
    for _ in range(5):
        await asyncio.sleep(0)
        ticks += 1
    assert ticks == 5
    assert not task.done()
    assert len(worker_threads) == 1
    assert worker_threads[0] != main_thread

    release.set()
    details = await task
    assert details is not None
    assert details["context.span_id"] == "span_0"


def _make_service(monkeypatch, query_fn):
    monkeypatch.setenv("INTER_RATER_ENABLED", "true")
    monkeypatch.setenv("INTER_RATER_PROJECT", "test-project")
    monkeypatch.setenv("PHOENIX_PROJECT_NAME", "test-project")
    monkeypatch.setenv("INTER_RATER_MAX_RATINGS", "2")
    monkeypatch.setenv("INTER_RATER_REVIEWERS", "2")
    monkeypatch.setenv("INTER_RATER_SESSIONS_PER_USER", "2")
    monkeypatch.setenv("INTER_RATER_DEFAULT_UI", "false")
    monkeypatch.setenv("REDIS_URL", "redis://unused-for-unit-test:6379/0")
    monkeypatch.delenv("INTER_RATER_POOL_MANIFEST", raising=False)

    fake_phoenix_mod = types.ModuleType("backend.services.phoenix_client")
    fake_phoenix_mod.phoenix_client = types.SimpleNamespace(
        query_spans_for_inter_rating=query_fn
    )
    monkeypatch.setitem(sys.modules, "backend.services.phoenix_client", fake_phoenix_mod)

    fake_pool_mod = types.ModuleType("backend.services.inter_rater_pool")
    fake_pool_mod.MANIFEST_PATH_ENV = "INTER_RATER_POOL_MANIFEST"
    fake_pool_mod.manifest_path = lambda: None
    fake_pool_mod.inter_rater_pool = types.SimpleNamespace(
        load=lambda: None,
        restrict_with_fingerprint=lambda sessions: (sessions, None),
    )
    monkeypatch.setitem(sys.modules, "backend.services.inter_rater_pool", fake_pool_mod)

    fake_snapshot_mod = types.ModuleType("backend.services.inter_rater_pool_snapshot")
    fake_snapshot_mod.inter_rater_pool_snapshot_registry = types.SimpleNamespace(
        lock_wait_seconds=lambda: 30.0,
        publish=AsyncMock(return_value=None),
    )
    monkeypatch.setitem(
        sys.modules, "backend.services.inter_rater_pool_snapshot", fake_snapshot_mod
    )

    return InterRaterService()


def _sample_sessions():
    return [
        {"span_id": "span_1", "qa_id": "qa_1", "question": "q1", "answer": "a1"},
        {"span_id": "span_2", "qa_id": "qa_2", "question": "q2", "answer": "a2"},
    ]


@pytest.mark.asyncio
async def test_get_pool_coalesces_concurrent_cold_cache_misses(monkeypatch):
    entered = asyncio.Event()
    release = asyncio.Event()
    calls = 0

    async def slow_query(**kwargs):
        nonlocal calls
        calls += 1
        entered.set()
        await release.wait()
        return _sample_sessions()

    service = _make_service(monkeypatch, slow_query)

    tasks = [
        asyncio.create_task(service._get_pool(include_citations=True))
        for _ in range(5)
    ]
    await entered.wait()
    await asyncio.sleep(0)
    assert calls == 1

    release.set()
    results = await asyncio.gather(*tasks)

    assert calls == 1
    first = results[0]
    assert all(result == first for result in results)
    # Idle lock entries are pruned once all callers finish.
    assert service._pool_locks.get(asyncio.get_running_loop()) == {}


@pytest.mark.asyncio
async def test_get_pool_releases_lock_on_error_and_allows_retry(monkeypatch):
    first_entered = asyncio.Event()
    release_first = asyncio.Event()
    calls = 0

    async def flaky_query(**kwargs):
        nonlocal calls
        calls += 1
        if calls == 1:
            first_entered.set()
            await release_first.wait()
            raise ValueError("temporary phoenix failure")
        return _sample_sessions()

    service = _make_service(monkeypatch, flaky_query)

    t1 = asyncio.create_task(service._get_pool(include_citations=False))
    await first_entered.wait()
    t2 = asyncio.create_task(service._get_pool(include_citations=False))
    await asyncio.sleep(0)

    release_first.set()
    with pytest.raises(ValueError, match="temporary phoenix failure"):
        await t1

    # Waiting caller acquires the released lock, retries, and populates cache.
    sessions, fingerprint, snapshot_id = await t2
    assert calls == 2
    assert len(sessions) == 2
    assert fingerprint is None
    assert snapshot_id
    assert service._pool_locks.get(asyncio.get_running_loop()) == {}


@pytest.mark.asyncio
async def test_get_pool_does_not_serialize_distinct_cache_keys(monkeypatch):
    both_entered = asyncio.Event()
    in_flight: set[bool] = set()

    async def barrier_query(**kwargs):
        in_flight.add(kwargs["include_citations"])
        if len(in_flight) == 2:
            both_entered.set()
        await asyncio.wait_for(both_entered.wait(), timeout=2.0)
        return _sample_sessions()

    service = _make_service(monkeypatch, barrier_query)

    r_with, r_without = await asyncio.gather(
        service._get_pool(include_citations=True),
        service._get_pool(include_citations=False),
    )

    assert len(r_with[0]) == 2
    assert len(r_without[0]) == 2
    assert service._pool_locks.get(asyncio.get_running_loop()) == {}


@pytest.mark.asyncio
async def test_get_pool_cancelled_waiter_does_not_leak_lock(monkeypatch):
    entered = asyncio.Event()
    release = asyncio.Event()

    async def slow_query(**kwargs):
        entered.set()
        await release.wait()
        return _sample_sessions()

    service = _make_service(monkeypatch, slow_query)

    owner = asyncio.create_task(service._get_pool(include_citations=True))
    await entered.wait()
    waiter = asyncio.create_task(service._get_pool(include_citations=True))
    await asyncio.sleep(0)

    waiter.cancel()
    with pytest.raises(asyncio.CancelledError):
        await waiter

    release.set()
    sessions, _, _ = await owner
    assert len(sessions) == 2
    assert service._pool_locks.get(asyncio.get_running_loop()) == {}


def test_get_pool_single_flight_works_across_successive_event_loops(monkeypatch):
    calls = 0

    async def query(**kwargs):
        nonlocal calls
        calls += 1
        await asyncio.sleep(0)
        return _sample_sessions()

    service = _make_service(monkeypatch, query)

    async def run_concurrent():
        return await asyncio.gather(
            service._get_pool(include_citations=True),
            service._get_pool(include_citations=True),
        )

    first = asyncio.run(run_concurrent())
    assert calls == 1
    assert first[0] == first[1]

    # Expire cache and run again on a brand-new event loop with the same service.
    service._pool_cache.clear()
    second = asyncio.run(run_concurrent())
    assert calls == 2
    assert second[0] == second[1]
