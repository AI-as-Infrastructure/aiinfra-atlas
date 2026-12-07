"""Self-hosted Phoenix configuration (update-phoenix-self-hosted)."""

import importlib.util
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]


# The one endpoint setting

def test_endpoint_unset_fails_naming_the_setting(monkeypatch):
    from backend.services.phoenix_endpoint import phoenix_endpoint

    monkeypatch.delenv("PHOENIX_COLLECTOR_ENDPOINT", raising=False)
    with pytest.raises(ValueError, match="PHOENIX_COLLECTOR_ENDPOINT"):
        phoenix_endpoint()


def test_endpoint_normalised(monkeypatch):
    from backend.services.phoenix_endpoint import phoenix_endpoint

    monkeypatch.setenv("PHOENIX_COLLECTOR_ENDPOINT", '"http://127.0.0.1:6006/"')
    assert phoenix_endpoint() == "http://127.0.0.1:6006"


def test_annotations_cache_has_no_fallback(monkeypatch):
    from backend.services.annotations_cache import AnnotationsCache

    monkeypatch.delenv("PHOENIX_COLLECTOR_ENDPOINT", raising=False)
    with pytest.raises(ValueError, match="PHOENIX_COLLECTOR_ENDPOINT"):
        AnnotationsCache()._phoenix_endpoint


def test_no_hosted_phoenix_url_in_code():
    hits = subprocess.run(
        ["git", "grep", "-l", "app.phoenix.arize.com", "--", "backend", "utils", "deploy", "Makefile"],
        cwd=ROOT, capture_output=True, text=True,
    ).stdout.split()
    assert [h for h in hits if not h.endswith((".bin", ".sqlite3"))] == []


# Trace exporter header: encoded, so the key is accepted and never echoed

def test_otlp_headers_are_url_encoded():
    from backend.telemetry.core import otlp_headers

    value = otlp_headers("abc.def-123", "Hansard Interrating")
    assert " " not in value
    assert value == "Authorization=Bearer%20abc.def-123,project_name=Hansard%20Interrating"


KEY = "eyJ0eXAi.eyJqdGki.bLLym0X"


def test_otlp_headers_parse_without_warning(caplog):
    # Strict parsing, as the OTLP exporter and the Phoenix client use it
    from opentelemetry.util.re import parse_env_headers

    from backend.telemetry.core import otlp_headers

    parsed = parse_env_headers(otlp_headers(KEY, "p"))
    assert parsed["authorization"] == f"Bearer {KEY}"
    assert KEY not in caplog.text


def test_unencoded_header_is_dropped_and_leaks(caplog):
    """The failure the encoding prevents: auth silently missing, key in the log."""
    from opentelemetry.util.re import parse_env_headers

    assert parse_env_headers(f"Authorization=Bearer {KEY}") == {}
    assert KEY in caplog.text


# Backup script

@pytest.fixture
def backup(monkeypatch, tmp_path):
    # The script loads an env file at import; point it at nothing.
    monkeypatch.setenv("PHOENIX_ENV_FILE", str(tmp_path / "none.env"))
    monkeypatch.setenv("PHOENIX_BACKUP_ROOT", str(tmp_path / "out"))
    spec = importlib.util.spec_from_file_location(
        "phoenix_backup_prod", ROOT / "utils" / "scripts" / "phoenix_backup_prod.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_backup_client_uses_collector_endpoint(backup, monkeypatch):
    seen = {}

    def fake_client(**kwargs):
        seen.update(kwargs)
        return object()

    monkeypatch.setattr(backup, "Client", fake_client)
    monkeypatch.setenv("PHOENIX_COLLECTOR_ENDPOINT", "http://127.0.0.1:6006/")
    monkeypatch.setenv("PHOENIX_API_KEY", "k")
    backup.init_client()
    assert seen["base_url"] == "http://127.0.0.1:6006"


def test_backup_client_requires_endpoint(backup, monkeypatch):
    monkeypatch.delenv("PHOENIX_COLLECTOR_ENDPOINT", raising=False)
    with pytest.raises(SystemExit):
        backup.init_client()


def test_database_backup_is_consistent_copy(backup, monkeypatch, tmp_path):
    src = tmp_path / "phoenix.db"
    with sqlite3.connect(src) as db:
        db.execute("create table spans (id text)")
        db.executemany("insert into spans values (?)", [(f"s{i}",) for i in range(50)])
    monkeypatch.setenv("PHOENIX_DB_PATH", str(src))

    out = tmp_path / "day"
    backup.backup_database(out)

    with sqlite3.connect(out / "phoenix.db") as copy:
        assert copy.execute("select count(*) from spans").fetchone()[0] == 50
    assert (out / "phoenix.db").stat().st_mode & 0o777 == 0o600


@pytest.mark.parametrize("path", [None, "/nonexistent/phoenix.db"])
def test_database_backup_requires_the_file(backup, monkeypatch, tmp_path, path):
    if path is None:
        monkeypatch.delenv("PHOENIX_DB_PATH", raising=False)
    else:
        monkeypatch.setenv("PHOENIX_DB_PATH", path)
    with pytest.raises(SystemExit):
        backup.backup_database(tmp_path / "day")
