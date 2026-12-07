"""
The inter-rater span query's time window and limits.

Regression: a study pool seeded more than 30 days before the session vanished,
because the query looked back a fixed 30 days, and organic traffic in the same
project could push seeded spans past a recency cut before restriction.
"""

from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock

import pandas as pd
import pytest

from backend.services import annotations_cache as cache_module
from backend.services import phoenix_client as client_module


def _spans(n):
    now = datetime.now()
    return pd.DataFrame({
        "context.span_id": [f"span_{i}" for i in range(n)],
        "start_time": [now - timedelta(minutes=i) for i in range(n)],
        "attributes.output.value": ["an answer long enough"] * n,
        "attributes.qa_id": [f"qa_{i}" for i in range(n)],
        "attributes.input.value": ["question"] * n,
    })


class _FakePhoenix:
    def __init__(self, rows):
        self.rows = rows
        self.calls = []

    def get_spans_dataframe(self, filter_condition=None, **kwargs):
        self.calls.append(kwargs)
        return _spans(self.rows)


@pytest.fixture
def client(monkeypatch):
    def make(rows):
        c = client_module.PhoenixAPIClient.__new__(client_module.PhoenixAPIClient)
        c.client = _FakePhoenix(rows)
        c.has_phoenix_client = True
        c.project_name = "test-project"
        return c

    cache = cache_module.annotations_cache
    monkeypatch.setattr(cache, "refresh_spans", AsyncMock(return_value=True))
    monkeypatch.setattr(cache, "get_user_feedback", lambda span_id: {})
    monkeypatch.setattr(cache, "get_inter_rater_count", lambda span_id: 0)
    return make


async def test_since_overrides_the_30_day_window(client):
    c = client(3)
    seeded = datetime(2026, 10, 29, 22, 31, 33, tzinfo=timezone.utc)

    await c.query_spans_for_inter_rating(limit=None, since=seeded, include_citations=False)

    start = c.client.calls[0]["start_time"]
    assert start.tzinfo is None  # naive local, like end_time
    assert start == seeded.astimezone().replace(tzinfo=None)


async def test_limit_none_returns_every_span(client):
    c = client(250)
    sessions = await c.query_spans_for_inter_rating(limit=None, include_citations=False)
    assert len(sessions) == 250


async def test_adhoc_limit_still_applies(client):
    c = client(250)
    sessions = await c.query_spans_for_inter_rating(limit=200, include_citations=False)
    assert len(sessions) == 200


async def test_phoenix_limit_is_explicit(client):
    c = client(3)
    await c.query_spans_for_inter_rating(limit=None, include_citations=False)
    assert c.client.calls[0]["limit"] == client_module.SPAN_QUERY_LIMIT


async def test_possibly_truncated_result_is_refused(client, monkeypatch):
    monkeypatch.setattr(client_module, "SPAN_QUERY_LIMIT", 5)
    c = client(5)
    with pytest.raises(ValueError, match="truncated"):
        await c.query_spans_for_inter_rating(limit=None, include_citations=False)
