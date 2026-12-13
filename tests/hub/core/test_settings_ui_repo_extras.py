"""Tests for the repo-extras settings: GitHub link, chores, chore label, buttons."""

from __future__ import annotations

import pytest

from mcp_coder.hub.core import settings_ui
from mcp_coder.hub.core.model import RepoName
from mcp_coder.hub.core.settings import Settings
from mcp_coder.hub.core.settings_ui import (
    CHORE_LABEL,
    CHORES,
    DEFAULT_CHORE_LABEL,
    GITHUB_LINK,
    OPEN_REPO_SESSION,
    VERIFY,
    ChoreIssue,
    setting_key,
)
from tests.hub.builders import make_issue, make_snapshot

REPO = RepoName("a")


@pytest.fixture(name="repo_url")
def fixture_repo_url(monkeypatch: pytest.MonkeyPatch) -> None:
    """Config ``repo_url`` of every repo: ``https://github.com/owner/a``."""

    def fake_get_config_values(
        keys: list[tuple[str, str, str | None]],
    ) -> dict[tuple[str, str], object]:
        return {
            (section, key): "https://github.com/owner/a" if key == "repo_url" else None
            for section, key, _env in keys
        }

    monkeypatch.setattr(settings_ui, "get_config_values", fake_get_config_values)


@pytest.fixture(name="config_fails")
def fixture_config_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every config read raises."""

    def failing(
        keys: list[tuple[str, str, str | None]],
    ) -> dict[tuple[str, str], object]:
        raise ValueError(f"bad config: {keys}")

    monkeypatch.setattr(settings_ui, "get_config_values", failing)


@pytest.mark.usefixtures("repo_url")
def test_github_link_is_the_repo_https_url() -> None:
    assert GITHUB_LINK.value(REPO, Settings({}), make_snapshot()) == (
        "https://github.com/owner/a"
    )


@pytest.mark.usefixtures("config_fails")
def test_github_link_is_none_on_a_config_error() -> None:
    assert GITHUB_LINK.value(REPO, Settings({}), make_snapshot()) is None


def test_github_link_is_registered() -> None:
    assert (GITHUB_LINK.id, GITHUB_LINK.kind, GITHUB_LINK.key) == (
        "github",
        "link",
        None,
    )
    assert GITHUB_LINK.order == 10
    assert GITHUB_LINK.short_label == "Repo"


def test_chore_label_defaults_to_chores() -> None:
    assert DEFAULT_CHORE_LABEL == "chores"
    assert CHORE_LABEL.value(REPO, Settings({}), make_snapshot()) == "chores"


def test_chore_label_reads_the_saved_value() -> None:
    settings = Settings({"repo_extras": {"a": {"chore_label": "housekeeping"}}})
    assert CHORE_LABEL.value(REPO, settings, make_snapshot()) == "housekeeping"


def test_chore_label_empty_falls_back_to_default() -> None:
    settings = Settings({"repo_extras": {"a": {"chore_label": ""}}})
    assert CHORE_LABEL.value(REPO, settings, make_snapshot()) == "chores"


def test_chore_label_key_and_kind() -> None:
    assert CHORE_LABEL.kind == "text"
    assert setting_key(CHORE_LABEL, REPO) == "repo_extras.a.chore_label"


@pytest.mark.usefixtures("repo_url")
def test_chores_lists_open_labelled_issues_of_the_repo() -> None:
    issues = {
        ("Owner/A", 7): make_issue(
            7, repo="Owner/A", labels=["Chores", "status-01:created"], title="Seven"
        ),
        ("owner/a", 3): make_issue(3, repo="owner/a", labels=["chores"], title="Three"),
        ("owner/a", 4): make_issue(
            4, repo="owner/a", labels=["chores"], state="closed"
        ),
        ("owner/a", 5): make_issue(5, repo="owner/a", labels=["bug"]),
        ("owner/b", 6): make_issue(6, repo="owner/b", labels=["chores"]),
    }
    value = CHORES.value(REPO, Settings({}), make_snapshot(issues=issues))
    assert value == (
        ChoreIssue(3, "Three", "", "https://github.com/owner/a/issues/3"),
        ChoreIssue(
            7, "Seven", "status-01:created", "https://github.com/Owner/A/issues/7"
        ),
    )


@pytest.mark.usefixtures("repo_url")
def test_chores_show_the_ignore_status_label_instead_of_the_status() -> None:
    issues = {
        ("owner/a", 8): make_issue(
            8,
            repo="owner/a",
            labels=["chores", "Epic", "status-01:created"],
            title="Eight",
        ),
    }
    value = CHORES.value(REPO, Settings({}), make_snapshot(issues=issues))
    assert value == (
        ChoreIssue(8, "Eight", "Epic", "https://github.com/owner/a/issues/8"),
    )


@pytest.mark.usefixtures("repo_url")
def test_chores_uses_the_saved_label() -> None:
    issues = {
        ("owner/a", 1): make_issue(1, repo="owner/a", labels=["chores"]),
        ("owner/a", 2): make_issue(2, repo="owner/a", labels=["HouseKeeping"]),
    }
    settings = Settings({"repo_extras": {"a": {"chore_label": "housekeeping"}}})
    value = CHORES.value(REPO, settings, make_snapshot(issues=issues))
    assert [issue.number for issue in value] == [2]


@pytest.mark.usefixtures("repo_url")
def test_chores_is_a_dash_when_show_is_off() -> None:
    issues = {("owner/a", 1): make_issue(1, repo="owner/a", labels=["chores"])}
    settings = Settings({"repos": {"a": {"show": False}}})
    assert CHORES.value(REPO, settings, make_snapshot(issues=issues)) == "–"


@pytest.mark.usefixtures("config_fails")
def test_chores_is_a_dash_on_a_config_error() -> None:
    assert CHORES.value(REPO, Settings({}), make_snapshot()) == "–"


def test_chores_is_registered() -> None:
    assert (CHORES.id, CHORES.kind, CHORES.key, CHORES.order) == (
        "chores",
        "chores",
        None,
        50,
    )


def test_buttons_are_registered_with_their_action_ids(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert (VERIFY.id, VERIFY.kind, VERIFY.order) == ("verify_repo", "button", 60)
    assert (OPEN_REPO_SESSION.id, OPEN_REPO_SESSION.kind, OPEN_REPO_SESSION.order) == (
        "open_repo_session",
        "button",
        70,
    )
    monkeypatch.setattr(
        settings_ui, "verify_repo_disabled", lambda repo: f"verify off for {repo}"
    )
    monkeypatch.setattr(
        settings_ui, "open_repo_session_disabled", lambda repo: f"open off for {repo}"
    )
    settings = Settings({})
    assert VERIFY.disabled is not None
    assert VERIFY.disabled(RepoName("a"), settings) == "verify off for a"
    assert OPEN_REPO_SESSION.disabled is not None
    assert OPEN_REPO_SESSION.disabled(RepoName("a"), settings) == "open off for a"
    assert VERIFY.value(REPO, Settings({}), make_snapshot()) is None
    assert OPEN_REPO_SESSION.value(REPO, Settings({}), make_snapshot()) is None
