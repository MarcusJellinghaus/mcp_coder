"""Tests for hub.core.settings_ui: the Show repo setting and ``setting_key``."""

from __future__ import annotations

from typing import Any

import pytest

from mcp_coder.hub.core import settings_ui
from mcp_coder.hub.core.cycles.bot_config import BotConfigProblem
from mcp_coder.hub.core.model import HubSnapshot, RepoName
from mcp_coder.hub.core.settings import Settings
from mcp_coder.hub.core.settings_ui import (
    AUTO_MERGE,
    CHORE_LABEL,
    CHORES,
    GITHUB_LINK,
    INTERACTIVE,
    LAUNCH_BOT,
    OPEN_REPO_SESSION,
    REPO_SETTINGS,
    SHOW,
    VERIFY,
    RepoSetting,
    RepoSettingKind,
    header_label,
    setting_key,
)
from mcp_coder.hub.core.ui_registry import LAUNCH_BOT_TOOLTIP
from tests.hub.conftest import make_snapshot

REPO = RepoName("coder")


def test_repo_settings_registered() -> None:
    assert REPO_SETTINGS == [
        GITHUB_LINK,
        SHOW,
        INTERACTIVE,
        LAUNCH_BOT,
        CHORES,
        VERIFY,
        OPEN_REPO_SESSION,
        AUTO_MERGE,
        CHORE_LABEL,
    ]


def test_repo_settings_sort_into_the_table_column_order() -> None:
    ordered = sorted(REPO_SETTINGS, key=lambda s: s.order)
    assert [(s.id, s.order, header_label(s)) for s in ordered] == [
        ("github", 10, "Repo"),
        ("show", 20, "Show"),
        ("interactive", 30, "Interactive"),
        ("bot", 40, "Bot"),
        ("chores", 50, "Chores"),
        ("verify_repo", 60, "Verify"),
        ("open_repo_session", 70, "Open session"),
        ("auto_merge", 80, "auto_merge"),
        ("chore_label", 90, "Chore label"),
    ]
    orders = [s.order for s in REPO_SETTINGS]
    assert len(set(orders)) == len(orders)


def test_header_label_prefers_the_short_label() -> None:
    assert header_label(INTERACTIVE) == "Interactive"
    assert INTERACTIVE.label == "Launch interactive"
    assert SHOW.short_label is None
    assert header_label(SHOW) == "Show"


def test_show_is_registered() -> None:
    assert (SHOW.id, SHOW.kind, SHOW.key) == ("show", "toggle", "repos.{repo}.show")
    assert SHOW.tooltip == "Poll this repo and list its issues"
    assert SHOW.disabled is None


def test_f1_settings_are_registered() -> None:
    assert (INTERACTIVE.id, INTERACTIVE.label, INTERACTIVE.order, INTERACTIVE.kind) == (
        "interactive",
        "Launch interactive",
        30,
        "toggle",
    )
    assert (AUTO_MERGE.id, AUTO_MERGE.label, AUTO_MERGE.order, AUTO_MERGE.kind) == (
        "auto_merge",
        "auto_merge",
        80,
        "readonly",
    )
    assert AUTO_MERGE.key is None
    assert AUTO_MERGE.tooltip == "From config.toml (read-only)"


def test_interactive_key_fills_the_repo() -> None:
    assert setting_key(INTERACTIVE, RepoName("a")) == "repos.a.interactive"


def test_interactive_defaults_to_true() -> None:
    assert INTERACTIVE.value(REPO, Settings({}), make_snapshot()) is True


def test_interactive_reads_the_repo_entry() -> None:
    settings = Settings({"repos": {"coder": {"interactive": False}}})
    assert INTERACTIVE.value(REPO, settings, make_snapshot()) is False
    assert INTERACTIVE.value(RepoName("other"), settings, make_snapshot()) is True


@pytest.mark.parametrize(
    ("raw", "shown"), [(True, "on"), (None, "off"), (False, "off"), ("true", "off")]
)
def test_auto_merge_reads_the_coordinator_section(
    monkeypatch: pytest.MonkeyPatch, raw: object, shown: str
) -> None:
    calls: list[list[tuple[str, str, str | None]]] = []

    def fake_get_config_values(
        keys: list[tuple[str, str, str | None]],
    ) -> dict[tuple[str, str], object]:
        calls.append(keys)
        return {(section, key): raw for section, key, _env in keys}

    monkeypatch.setattr(settings_ui, "get_config_values", fake_get_config_values)
    assert AUTO_MERGE.value(REPO, Settings({}), make_snapshot()) == shown
    assert calls == [[("coordinator.repos.coder", "auto_merge", None)]]


def test_show_defaults_to_true() -> None:
    assert SHOW.value(REPO, Settings({}), make_snapshot()) is True


def test_show_reads_the_repo_entry() -> None:
    settings = Settings({"repos": {"coder": {"show": False}}})
    assert SHOW.value(REPO, settings, make_snapshot()) is False
    assert SHOW.value(RepoName("other"), settings, make_snapshot()) is True


def test_launch_bot_is_registered() -> None:
    assert (LAUNCH_BOT.id, LAUNCH_BOT.label, LAUNCH_BOT.order) == (
        "bot",
        "Launch bot",
        40,
    )
    assert (LAUNCH_BOT.kind, LAUNCH_BOT.key) == ("toggle", "repos.{repo}.bot")
    assert LAUNCH_BOT.tooltip == LAUNCH_BOT_TOOLTIP
    assert LAUNCH_BOT.disabled is not None
    assert setting_key(LAUNCH_BOT, REPO) == "repos.coder.bot"


_NO_JOB_PATH = BotConfigProblem(True, "no executor_job_path")
_INVALID = BotConfigProblem(False, "repo_url missing")


@pytest.mark.parametrize(
    ("problem", "saved", "value", "reason"),
    [
        (_NO_JOB_PATH, None, False, "no executor_job_path"),
        (_NO_JOB_PATH, True, True, None),
        (_INVALID, None, True, None),
        (_INVALID, False, False, None),
        (None, None, True, None),
        (None, False, False, None),
    ],
    ids=[
        "no-job-path-default",
        "no-job-path-saved-true",
        "invalid-section-default",
        "invalid-section-saved-false",
        "usable-default",
        "usable-saved-false",
    ],
)
def test_launch_bot_value_and_disabled(
    monkeypatch: pytest.MonkeyPatch,
    problem: BotConfigProblem | None,
    saved: bool | None,
    value: bool,
    reason: str | None,
) -> None:
    monkeypatch.setattr(settings_ui, "bot_config_problem", lambda _repo: problem)
    data: dict[str, Any] = {}
    if saved is not None:
        data = {"repos": {"coder": {"bot": saved}}}
    settings = Settings(data)
    assert LAUNCH_BOT.value(REPO, settings, make_snapshot()) is value
    assert LAUNCH_BOT.disabled is not None
    assert LAUNCH_BOT.disabled(REPO, settings) == reason


def test_setting_key_fills_the_repo() -> None:
    assert setting_key(SHOW, REPO) == "repos.coder.show"
    keyless = RepoSetting("info", "Info", 1, "readonly", None, lambda *_: "x")
    assert setting_key(keyless, REPO) is None


@pytest.mark.parametrize(
    "kind", ["toggle", "readonly", "link", "button", "text", "chores"]
)
@pytest.mark.parametrize("tooltip", [None, "explains it"])
def test_fake_setting_registers_and_gets_its_inputs(
    monkeypatch: pytest.MonkeyPatch, kind: RepoSettingKind, tooltip: str | None
) -> None:
    calls: list[tuple[RepoName, Settings, HubSnapshot]] = []

    def value(repo: RepoName, settings: Settings, snapshot: HubSnapshot) -> Any:
        calls.append((repo, settings, snapshot))
        return f"{repo}:{kind}"

    fake = RepoSetting("probe", "Probe", 99, kind, None, value, tooltip=tooltip)
    monkeypatch.setattr(
        settings_ui, "REPO_SETTINGS", [*settings_ui.REPO_SETTINGS, fake]
    )
    settings = Settings({"repos": {"coder": {"show": True}}})
    snapshot = make_snapshot()
    listed = {s.id: s for s in settings_ui.REPO_SETTINGS}
    assert listed["probe"].value(REPO, settings, snapshot) == f"coder:{kind}"
    assert calls == [(REPO, settings, snapshot)]
    assert listed["probe"].tooltip == tooltip
