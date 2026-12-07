"""Feedback sent before Phoenix has stored the span is retried, not lost."""

import httpx
import pytest

from backend.telemetry import feedback


class _Response:
    def __init__(self, status_code):
        self.status_code = status_code


def _client_returning(statuses, calls):
    class _Client:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        async def post(self, url, **kwargs):
            calls.append(url)
            return _Response(statuses[min(len(calls), len(statuses)) - 1])

    return _Client


@pytest.fixture
def no_sleep(monkeypatch):
    slept = []

    async def _sleep(seconds):
        slept.append(seconds)

    monkeypatch.setattr(feedback.asyncio, "sleep", _sleep)
    return slept


@pytest.fixture(autouse=True)
def phoenix_env(monkeypatch):
    monkeypatch.setenv("PHOENIX_COLLECTOR_ENDPOINT", "http://127.0.0.1:6006")
    monkeypatch.setenv("PHOENIX_API_KEY", "k")


@pytest.mark.asyncio
async def test_regular_feedback_waits_for_the_span(monkeypatch, no_sleep):
    calls = []
    monkeypatch.setattr(httpx, "AsyncClient", _client_returning([404, 404, 200], calls))

    ok = await feedback.submit_span_annotation("1f2e3d4c5b6a7980", {"feedback_text": "x"}, "qa",
                                               retry_missing_span=True)

    assert ok is True
    assert len(calls) == 3
    assert no_sleep == list(feedback.MISSING_SPAN_RETRY_DELAYS[:2])


@pytest.mark.asyncio
async def test_retries_are_bounded(monkeypatch, no_sleep):
    calls = []
    monkeypatch.setattr(httpx, "AsyncClient", _client_returning([404], calls))

    ok = await feedback.submit_span_annotation("1f2e3d4c5b6a7980", {"feedback_text": "x"}, "qa",
                                               retry_missing_span=True)

    assert ok is False
    assert len(calls) == len(feedback.MISSING_SPAN_RETRY_DELAYS) + 1


@pytest.mark.asyncio
async def test_without_retry_a_missing_span_fails_at_once(monkeypatch, no_sleep):
    """Inter-rater submissions hold a lock; a 404 there means the span is gone."""
    calls = []
    monkeypatch.setattr(httpx, "AsyncClient", _client_returning([404, 200], calls))

    ok = await feedback.submit_span_annotation("1f2e3d4c5b6a7980", {"feedback_text": "x"}, "qa")

    assert ok is False
    assert len(calls) == 1
    assert no_sleep == []
