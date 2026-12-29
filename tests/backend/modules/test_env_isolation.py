"""Regression tests for process environment isolation across pytest tests (#77)."""

import importlib
import os
import sys

from dotenv import load_dotenv


def test_direct_dotenv_mutation_is_contained(tmp_path):
    """Simulate a test (or backend.app import) calling load_dotenv(override=True)."""
    env_file = tmp_path / ".env.leaked"
    env_file.write_text(
        "ENVIRONMENT=development\n"
        "PHOENIX_PROJECT_NAME=Leaked-Dev-Project\n"
        "INTER_RATER_PROJECT=Leaked-Dev-Project\n"
        "REDIS_URL=redis://:secret@localhost:6379/1\n"
        "ATLAS_TEST_LEAK_SENTINEL=leaked\n",
        encoding="utf-8",
    )
    load_dotenv(dotenv_path=env_file, override=True)
    assert os.environ["ATLAS_TEST_LEAK_SENTINEL"] == "leaked"
    assert os.environ["PHOENIX_PROJECT_NAME"] == "Leaked-Dev-Project"


def test_previous_test_dotenv_mutation_did_not_leak():
    """Verify conftest._isolate_process_env unwound the previous test's os.environ."""
    assert "ATLAS_TEST_LEAK_SENTINEL" not in os.environ
    assert os.environ.get("PHOENIX_PROJECT_NAME") != "Leaked-Dev-Project"
    assert os.environ.get("INTER_RATER_PROJECT") != "Leaked-Dev-Project"


def test_importing_hardening_integration_does_not_mutate_environ(monkeypatch):
    """Importing test_hardening_integration must not set ENVIRONMENT at import time."""
    monkeypatch.delenv("ENVIRONMENT", raising=False)
    mod_name = "tests.backend.modules.test_hardening_integration"
    saved = sys.modules.pop(mod_name, None)
    try:
        importlib.import_module(mod_name)
        assert "ENVIRONMENT" not in os.environ
    finally:
        if saved is not None:
            sys.modules[mod_name] = saved
