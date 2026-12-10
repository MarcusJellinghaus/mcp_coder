"""Tests for hub.core.launch_notices: settings load problem and launch migration."""

from __future__ import annotations

import json
import logging
from pathlib import Path

import pytest

from mcp_coder.hub.core.launch_notices import (
    apply_settings_notices,
    log_settings_problem,
)
from mcp_coder.hub.core.repos import RepoName, RepoRegistry
from mcp_coder.hub.core.settings import (
    SETTINGS_VERSION,
    SETTINGS_VERSION_KEY,
    SettingsStore,
)
from tests.hub.conftest import make_registry

LAUNCH_LOGGER = "mcp_coder.hub.launch"


def _records(caplog: pytest.LogCaptureFixture) -> list[logging.LogRecord]:
    return [r for r in caplog.records if r.name == LAUNCH_LOGGER]


def test_config_error_skips_migration(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    hub_json = tmp_path / "hub.json"
    hub_json.write_text(json.dumps({"view_mode": "all"}), encoding="utf-8")
    store = SettingsStore(hub_json)

    with caplog.at_level(logging.INFO, logger=LAUNCH_LOGGER):
        apply_settings_notices(store, make_registry("a"), "config.toml broken")

    assert SETTINGS_VERSION_KEY not in json.loads(hub_json.read_text("utf-8"))
    assert store.get("repos.a") is None
    assert not _records(caplog)


def test_load_problem_logged_once_on_launch_logger(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    corrupt = tmp_path / "corrupt.json"
    corrupt.write_bytes(b"\x00" * 10)
    broken = SettingsStore(corrupt)
    problem = broken.load_problem
    assert problem is not None

    with caplog.at_level(logging.INFO, logger=LAUNCH_LOGGER):
        log_settings_problem(broken)
        apply_settings_notices(broken, make_registry("a"), None)

    records = _records(caplog)
    assert [r.levelno for r in records] == [logging.WARNING]
    assert records[0].getMessage().startswith(problem.text())
    assert str(corrupt) in records[0].getMessage()


def test_migrated_names_logged_once_at_info(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    hub_json = tmp_path / "hub.json"
    hub_json.write_text(
        json.dumps({"repos": {"b": {"bot": True, "interactive": True}}}),
        encoding="utf-8",
    )
    store = SettingsStore(hub_json)
    base = make_registry("a", "b")
    registry = RepoRegistry(
        refs=base.refs, errors={RepoName("bad"): "repo_url missing"}
    )

    with caplog.at_level(logging.INFO, logger=LAUNCH_LOGGER):
        apply_settings_notices(store, registry, None)
        apply_settings_notices(store, registry, None)

    records = _records(caplog)
    assert len(records) == 1
    assert records[0].levelno == logging.INFO
    assert records[0].getMessage() == (
        "Launch defaults are now on per repo; kept off for: a, bad"
    )
    saved = json.loads(hub_json.read_text("utf-8"))
    assert saved[SETTINGS_VERSION_KEY] == SETTINGS_VERSION
    assert saved["repos"]["bad"] == {"bot": False, "interactive": False}


def test_nothing_logged_for_current_file(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    store = SettingsStore(tmp_path / "hub.json")
    with caplog.at_level(logging.INFO, logger=LAUNCH_LOGGER):
        apply_settings_notices(store, make_registry("a"), None)
    assert not _records(caplog)
