"""Shared test setup."""

import os
import sqlite3
import sys
from pathlib import Path

import pytest
from hypothesis import settings

from mailcellar import gmailapi
from mailcellar.cli import configure_logging
from mailcellar.paths import CONFIG_ENV, DATA_ENV

TESTS = Path(__file__).parent

# Property tests (test_properties.py): a modest count locally, more in CI
# (HYPOTHESIS_PROFILE=ci). No deadline: a slow CI machine is not a failure.
settings.register_profile("dev", max_examples=100, deadline=None)
settings.register_profile("ci", max_examples=2_000, deadline=None)
settings.load_profile(os.environ.get("HYPOTHESIS_PROFILE", "dev"))


@pytest.fixture(autouse=True)
def default_roots(monkeypatch, tmp_path):
    """
    Every test uses data/ and config/ in its own temporary folder, whatever
    the developer's $MAILCELLAR_DATA, $MAILCELLAR_CONFIG or
    ~/.config/mailcellar say: a test must never reach real backups or tokens.
    The paths are absolute, so a test that doesn't chdir still writes there,
    not into the folder pytest runs in. A test that unsets them falls back to
    the defaults under ~, so ~ is the test's own folder too, never the
    developer's home with ~/mailcellar in it.
    """
    monkeypatch.setenv(DATA_ENV, str(tmp_path / "data"))
    monkeypatch.setenv(CONFIG_ENV, str(tmp_path / "config"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    configure_logging()  # as `mailcellar` does; tests calling a command's main see its log
    monkeypatch.setattr(gmailapi, "_held", {})  # modify tokens held by one "run" stay in it


@pytest.fixture(autouse=True)
def close_test_connections(monkeypatch):
    """
    Close the SQLite connections a test opens itself (to inspect a database)
    when it ends. Connections the code under test opens are left alone: it
    must close them, and pyproject.toml makes a leaked one fail the test.
    """
    opened = []
    connect = sqlite3.connect

    def tracked(*args, **kwargs):
        con = connect(*args, **kwargs)
        if Path(sys._getframe(1).f_code.co_filename).parent == TESTS:
            opened.append(con)
        return con

    monkeypatch.setattr(sqlite3, "connect", tracked)
    yield
    for con in opened:
        con.close()


OPT_IN = {
    "imap_server": "opt-in: uv run pytest -m imap_server (podman or docker)",
    "mcp_client": "opt-in: uv run pytest -m mcp_client (downloads the MCP SDK)",
}


def pytest_collection_modifyitems(config, items):
    """
    The opt-in tests (Dovecot in a container, the MCP SDK's client) run only
    when -m names them; otherwise they show as skipped, saying how to run
    them, also when their file is named on the command line.
    """
    asked = config.option.markexpr or ""
    for marker, reason in OPT_IN.items():
        if marker in asked:
            continue
        skip = pytest.mark.skip(reason=reason)
        for item in items:
            if marker in item.keywords:
                item.add_marker(skip)


@pytest.fixture
def listing_from(monkeypatch):
    """
    use(box): `mailcellar forget --deleted` (and `backup --prune`, which runs
    it) lists `box`, a FakeMailbox, instead of a real mailbox; types the
    count forget asks for; and reports no second copies.
    """
    import re

    from mailcellar import mailbox
    from mailcellar.offload import forget_cli

    def use(box):
        monkeypatch.setattr(mailbox, "opener", lambda config: lambda account, scope: box)
        monkeypatch.setattr(
            "builtins.input", lambda prompt: re.search(r"Type (\d+)", prompt).group(1)
        )
        monkeypatch.setattr(forget_cli, "second_copy_report", lambda root, newest: [])

    return use
