"""Tests for hub.core.launch_notices: settings notices and launch repo set changes."""

from __future__ import annotations

import dataclasses
import json
import logging
from pathlib import Path

import pytest

from mcp_coder.hub.core.launch_notices import (
    apply_settings_notices,
    log_launch_changes,
    log_settings_problem,
)
from mcp_coder.hub.core.repos import RepoName, RepoRegistry
from mcp_coder.hub.core.settings import (
    SETTINGS_VERSION,
    SETTINGS_VERSION_KEY,
    Settings,
    SettingsStore,
)
from tests.hub.builders import make_config_problem, make_registry, make_repo_ref

LAUNCH_LOGGER = "mcp_coder.hub.launch"
BOT_LOGGER = "mcp_coder.hub.bot"


def _records(
    caplog: pytest.LogCaptureFixture, name: str = LAUNCH_LOGGER
) -> list[logging.LogRecord]:
    return [r for r in caplog.records if r.name == name]


def test_config_error_skips_migration(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    hub_json = tmp_path / "hub.json"
    hub_json.write_text(json.dumps({"view_mode": "all"}), encoding="utf-8")
    store = SettingsStore(hub_json)

    with caplog.at_level(logging.INFO, logger=LAUNCH_LOGGER):
        apply_settings_notices(store, make_registry("a"), make_config_problem())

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


JOB_REGISTRY = RepoRegistry(
    refs=(
        dataclasses.replace(make_repo_ref("a", 0), executor_job_path="Folder/a"),
        make_repo_ref("b", 1),
    )
)
A, B = RepoName("a"), RepoName("b")


def _log_changes(
    caplog: pytest.LogCaptureFixture,
    old: dict[str, tuple[RepoName, ...]],
    new: dict[str, tuple[RepoName, ...]],
    settings: Settings | None = None,
) -> None:
    with caplog.at_level(logging.INFO):
        log_launch_changes(
            old, new, JOB_REGISTRY, settings if settings is not None else Settings({})
        )


def test_first_empty_bot_set_logs_one_warning(
    caplog: pytest.LogCaptureFixture,
) -> None:
    _log_changes(caplog, {}, {"bot": ()})
    records = _records(caplog, BOT_LOGGER)
    assert [r.levelno for r in records] == [logging.WARNING]
    assert records[0].getMessage() == (
        "Launch bot is on but no repo is enabled: tick repos in Settings → Repos…"
    )
    assert not _records(caplog)


def test_unchanged_set_logs_nothing(caplog: pytest.LogCaptureFixture) -> None:
    _log_changes(
        caplog, {"bot": (), "interactive": (A,)}, {"bot": (), "interactive": (A,)}
    )
    assert not caplog.records


def test_non_empty_bot_set_logs_repos_and_left_out(
    caplog: pytest.LogCaptureFixture,
) -> None:
    _log_changes(caplog, {"bot": ()}, {"bot": (A,)})
    (record,) = _records(caplog, BOT_LOGGER)
    assert record.levelno == logging.INFO
    assert record.getMessage() == ("Launch bot: a; left out (no executor_job_path): b")


def test_non_empty_bot_set_without_left_out(caplog: pytest.LogCaptureFixture) -> None:
    settings = Settings({"repos": {"b": {"bot": True}}})
    _log_changes(caplog, {}, {"bot": (A, B)}, settings)
    (record,) = _records(caplog, BOT_LOGGER)
    assert record.getMessage() == "Launch bot: a, b"


def test_interactive_uses_the_launch_logger(caplog: pytest.LogCaptureFixture) -> None:
    _log_changes(caplog, {}, {"interactive": (A, B)})
    _log_changes(caplog, {"interactive": (A, B)}, {"interactive": ()})
    records = _records(caplog)
    assert [(r.levelno, r.getMessage()) for r in records] == [
        (logging.INFO, "Launch interactive: a, b"),
        (
            logging.WARNING,
            "Launch interactive is on but no repo is enabled:"
            " tick repos in Settings → Repos…",
        ),
    ]
    assert not _records(caplog, BOT_LOGGER)


def test_key_disappearing_logs_nothing(caplog: pytest.LogCaptureFixture) -> None:
    _log_changes(caplog, {"bot": (A,), "interactive": ()}, {})
    assert not caplog.records
