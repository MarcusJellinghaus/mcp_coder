"""Regression tests for issue #1722: Launch bot — on means on, clear diagnostics."""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from mcp_coder.hub.core.cycles.base import CycleContext
from mcp_coder.hub.core.cycles.launch_bot import (
    BOT_SUMMARY,
    BotSummary,
    LaunchBotCycle,
)
from mcp_coder.hub.core.footer.launch_bot import render_launch_bot
from mcp_coder.hub.core.footer.sessions import render_sessions
from mcp_coder.hub.core.log_buffer import (
    HUB_FILE_ID,
    LAUNCH_LOG_ID,
    LOG_BUFFER_ID,
    RingBufferHandler,
    set_log_level,
)
from mcp_coder.hub.core.log_handlers import LOG_HANDLERS, build_log_handlers
from mcp_coder.hub.core.model import Attention, Fact, empty_snapshot
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.repos import RepoRegistry
from mcp_coder.hub.core.settings import SETTINGS_VERSION, Settings, SettingsStore
from mcp_coder.hub.core.sources.jenkins import EXECUTORS
from mcp_coder.hub.core.view_modes import ALL
from mcp_coder.workflows.coordinator.cycle import DispatchCycleResult
from mcp_coder.workflows.coordinator.dispatch_lock import LockHolder
from tests.hub.conftest import make_issue, make_repo_ref


def test_settings_migration_v1_to_v2(tmp_path: Path) -> None:
    path = tmp_path / "hub.json"
    path.write_text(json.dumps({"launch": {"bot": True}}), encoding="utf-8")
    store = SettingsStore(path)
    migrated = store.migrate_repo_defaults(["repo_a", "repo_b"])
    assert migrated == ["repo_a", "repo_b"]
    assert store.get("repos.repo_a.bot") is False
    assert store.get("repos.repo_a.interactive") is False
    assert store.get("settings_version") == SETTINGS_VERSION
    # Second call is a no-op
    assert store.migrate_repo_defaults(["repo_c"]) == []
    assert store.get("repos.repo_c.bot") is True


def test_settings_fresh_install_gets_new_defaults(tmp_path: Path) -> None:
    path = tmp_path / "hub.json"
    store = SettingsStore(path)
    assert store.get("repos.any_repo.bot") is True
    assert store.get("repos.any_repo.interactive") is True
    assert store.get("settings_version") == SETTINGS_VERSION
    assert store.migrate_repo_defaults(["any_repo"]) == []


def test_settings_corrupt_file_records_load_warning(tmp_path: Path) -> None:
    path = tmp_path / "hub.json"
    path.write_text("{not valid json", encoding="utf-8")
    store = SettingsStore(path)
    assert store.load_warning is not None
    assert store.get("repos.any_repo.bot") is True
    assert store.get("settings_version") == SETTINGS_VERSION


def test_footer_no_repo_enabled_bot_and_sessions() -> None:
    now = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)
    snap = empty_snapshot(ALL, now)
    # Neither toggle in launch_repos -> None
    assert render_launch_bot(snap) is None
    assert render_sessions(snap) is None

    # Empty tuple in launch_repos -> yellow "no repo enabled"
    snap_empty = empty_snapshot(ALL, now)
    object.__setattr__(snap_empty, "launch_repos", {"bot": (), "interactive": ()})
    bot_item = render_launch_bot(snap_empty)
    assert bot_item is not None
    assert bot_item.text == "Bot · no repo enabled"
    assert bot_item.attention == Attention.YELLOW

    sess_item = render_sessions(snap_empty)
    assert sess_item is not None
    assert sess_item.text == "sessions · no repo enabled"
    assert sess_item.attention == Attention.YELLOW


def test_launch_log_handler_level_independent_of_warning(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "mcp_coder.hub.core.log_handlers.get_user_app_data_dir",
        lambda _app: tmp_path,
    )
    settings = Settings({"log": {"level": "WARNING"}})
    handlers = build_log_handlers(LOG_HANDLERS, settings)
    assert LAUNCH_LOG_ID in handlers
    root = logging.getLogger()
    old_level = root.level
    for h in handlers.values():
        root.addHandler(h)
    try:
        set_log_level(handlers, logging.WARNING)
        assert root.level <= logging.INFO
        assert handlers[HUB_FILE_ID].level == logging.WARNING
        assert handlers[LOG_BUFFER_ID].level == logging.WARNING
        assert handlers[LAUNCH_LOG_ID].level == logging.INFO
        logging.getLogger("mcp_coder.hub.bot").info("bot info survives WARNING")
        for h in handlers.values():
            h.flush()
        buf: RingBufferHandler = handlers[LOG_BUFFER_ID]  # type: ignore[assignment]
        assert not any("bot info survives" in line.message for line in buf.snapshot_since(0))
        launch_log = (tmp_path / "logs" / "hub-launch.log").read_text(encoding="utf-8")
        assert "bot info survives WARNING" in launch_log
    finally:
        for h in handlers.values():
            root.removeHandler(h)
            h.close()
        root.setLevel(old_level)


def test_quiet_skip_without_executor_vs_broken_executor(monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture) -> None:
    monkeypatch.setattr(
        "mcp_coder.hub.core.cycles.launch_bot.load_repo_config",
        lambda repo: {} if repo == "no_exec" else {"executor_job_path": ""},
    )
    monkeypatch.setattr(
        "mcp_coder.hub.core.cycles.launch_bot.validate_repo_config",
        lambda repo, _cfg: (_ for _ in ()).throw(ValueError("bad executor")),
    )
    cycle = LaunchBotCycle(MagicMock(), MagicMock())
    settings = Settings({"repos": {"broken": {"bot": True}}})
    with caplog.at_level(logging.INFO, logger="mcp_coder.hub.bot"):
        usable, skipped = cycle._usable_repos(("no_exec", "broken"), settings)  # pylint: disable=protected-access
    assert usable == []
    assert skipped == (("broken", "bad executor"),)
    assert any("no executor_job_path" in r.message and r.levelno == logging.INFO for r in caplog.records)
    assert any("bad executor" in r.message and r.levelno == logging.WARNING for r in caplog.records)


def test_lock_held_5min_warning_and_clear(monkeypatch: pytest.MonkeyPatch) -> None:
    t0 = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)
    now_box = [t0]
    monkeypatch.setattr("mcp_coder.hub.core.cycles.launch_bot._now", lambda: now_box[0])
    monkeypatch.setattr(
        "mcp_coder.hub.core.cycles.launch_bot.load_repo_config",
        lambda _r: {"executor_job_path": "job/a"},
    )
    monkeypatch.setattr(
        "mcp_coder.hub.core.cycles.launch_bot.validate_repo_config",
        lambda _r, _c: None,
    )
    dispatch = MagicMock(
        return_value=DispatchCycleResult(
            started=0,
            failed=False,
            lock_skipped=True,
            holder=LockHolder(owner="coordinator", pid=4242, started=t0),
        )
    )
    cycle = LaunchBotCycle(dispatch, MagicMock())
    ref = make_repo_ref("a", 0)
    reg = RepoRegistry(refs=(ref,))
    issue = make_issue(1, labels=["status-02:awaiting-planning"])
    snap = empty_snapshot(ALL, t0)
    object.__setattr__(snap, "issues", {(ref.full_name, 1): issue})

    import threading
    ctx = CycleContext(
        repos=("a",),
        registry=reg,
        options=HubOptions(),
        settings=Settings({}),
        snapshot=snap,
        stop=threading.Event(),
        requested=True,
    )
    res1 = cycle.run(ctx)
    s1: BotSummary = res1.global_facts[BOT_SUMMARY].value
    assert s1.kind == "lock_held"
    assert s1.pid == 4242
    assert s1.since == t0
    assert s1.lock_warned is False

    # 6 minutes later, carry-over run with pending work triggers lock_warned
    now_box[0] = t0 + timedelta(minutes=6)
    object.__setattr__(snap, "global_facts", {BOT_SUMMARY: Fact(s1, t0)})
    ctx_timer = CycleContext(
        repos=("a",),
        registry=reg,
        options=HubOptions(),
        settings=Settings({}),
        snapshot=snap,
        stop=threading.Event(),
        requested=False,
    )
    res2 = cycle.run(ctx_timer)
    s2: BotSummary = res2.global_facts[BOT_SUMMARY].value
    assert s2.lock_warned is True

    # Next successful dispatch clears lock warning
    dispatch.return_value = DispatchCycleResult(started=1, failed=False, lock_skipped=False)
    res3 = cycle.run(ctx)
    s3: BotSummary = res3.global_facts[BOT_SUMMARY].value
    assert s3.kind == "dispatched"
    assert s3.lock_warned is False


def test_waiting_work_warning_over_10min(monkeypatch: pytest.MonkeyPatch) -> None:
    t0 = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)
    now_box = [t0]
    monkeypatch.setattr("mcp_coder.hub.core.cycles.launch_bot._now", lambda: now_box[0])
    monkeypatch.setattr(
        "mcp_coder.hub.core.cycles.launch_bot.load_repo_config",
        lambda _r: {"executor_job_path": "job/a"},
    )
    monkeypatch.setattr(
        "mcp_coder.hub.core.cycles.launch_bot.validate_repo_config",
        lambda _r, _c: None,
    )
    dispatch = MagicMock(return_value=DispatchCycleResult(started=0, failed=False, lock_skipped=False))
    cycle = LaunchBotCycle(dispatch, MagicMock())
    ref = make_repo_ref("a", 0)
    reg = RepoRegistry(refs=(ref,))
    issue = make_issue(7, labels=["status-02:awaiting-planning"])
    exec_fact = Fact(
        MagicMock(summary=MagicMock(busy_executors=0, queue_length=0)),
        t0,
    )
    snap = empty_snapshot(ALL, t0)
    object.__setattr__(snap, "issues", {(ref.full_name, 7): issue})
    object.__setattr__(snap, "global_facts", {EXECUTORS: exec_fact})

    import threading
    ctx = CycleContext(
        repos=("a",),
        registry=reg,
        options=HubOptions(),
        settings=Settings({}),
        snapshot=snap,
        stop=threading.Event(),
        requested=True,
    )
    res1 = cycle.run(ctx)
    assert res1.global_facts[BOT_SUMMARY].value.waiting_issues == ()

    now_box[0] = t0 + timedelta(minutes=11)
    res2 = cycle.run(ctx)
    assert res2.global_facts[BOT_SUMMARY].value.waiting_issues == (f"{ref.full_name}#7",)
