"""Tests for hub.core.settings_ui: the Show repo setting and ``setting_key``."""

from __future__ import annotations

from typing import Any

import pytest

from mcp_coder.hub.core import settings_ui
from mcp_coder.hub.core.model import HubSnapshot, RepoName
from mcp_coder.hub.core.settings import Settings
from mcp_coder.hub.core.settings_ui import (
    REPO_SETTINGS,
    SHOW,
    RepoSetting,
    RepoSettingKind,
    setting_key,
)
from tests.hub.conftest import make_snapshot

REPO = RepoName("coder")


def test_show_is_registered() -> None:
    assert REPO_SETTINGS == [SHOW]
    assert (SHOW.id, SHOW.kind, SHOW.key) == ("show", "toggle", "repos.{repo}.show")
    assert SHOW.tooltip == "Poll this repo and list its issues"
    assert SHOW.disabled is None


def test_show_defaults_to_true() -> None:
    assert SHOW.value(REPO, Settings({}), make_snapshot()) is True


def test_show_reads_the_repo_entry() -> None:
    settings = Settings({"repos": {"coder": {"show": False}}})
    assert SHOW.value(REPO, settings, make_snapshot()) is False
    assert SHOW.value(RepoName("other"), settings, make_snapshot()) is True


def test_setting_key_fills_the_repo() -> None:
    assert setting_key(SHOW, REPO) == "repos.coder.show"
    keyless = RepoSetting("info", "Info", 1, "readonly", None, lambda *_: "x")
    assert setting_key(keyless, REPO) is None


@pytest.mark.parametrize("kind", ["toggle", "readonly", "link", "button", "text"])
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
