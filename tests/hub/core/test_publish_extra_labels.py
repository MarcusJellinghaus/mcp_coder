"""Tests for hub.core.publish: "Label: X" groups in ``build_snapshot``."""

from __future__ import annotations

from typing import Any

import pytest

from mcp_coder.hub.core import publish
from mcp_coder.hub.core.assess import CONTRIBUTORS
from mcp_coder.hub.core.columns import COLUMNS
from mcp_coder.hub.core.groups import FAVOURITES_KEY, FlatGrouper
from mcp_coder.hub.core.labels import load_label_catalogue
from mcp_coder.hub.core.model import Fact, GroupKey, IssueKey
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.publish import PublishInputs, Registries, build_snapshot
from mcp_coder.hub.core.rows import ROW_SELECTORS
from mcp_coder.hub.core.settings import Settings
from mcp_coder.hub.core.state import StateView
from mcp_coder.hub.core.view_modes import VIEW_MODES
from tests.hub.builders import NOW, make_issue, make_registry

REGISTRY = make_registry("repo")
LABEL_ONLY: IssueKey = ("owner/repo", 1)
ACTIVE: IssueKey = ("owner/repo", 2)
OTHER: IssueKey = ("owner/repo", 3)
BUG_GROUP: GroupKey = ("label:bug", 0)


@pytest.fixture(autouse=True)
def fixture_no_status_rows(monkeypatch: pytest.MonkeyPatch) -> None:
    """Use the bundled catalogue and no session rows."""
    monkeypatch.setattr(publish, "load_label_catalogue", load_label_catalogue)
    monkeypatch.setattr(publish, "status_rows", lambda *args, **kwargs: [])


def _issues(**labels: list[str]) -> dict[IssueKey, Fact[Any]]:
    """Return open cached issues ``n<number>=labels``."""
    return {
        ("owner/repo", int(name[1:])): Fact(
            make_issue(int(name[1:]), labels=issue_labels), NOW
        )
        for name, issue_labels in labels.items()
    }


def _default_issues() -> dict[IssueKey, Fact[Any]]:
    """A label-only ``bug`` issue, an active ``bug`` issue, an active plain one."""
    return _issues(
        n1=["status-01:created", "bug"],
        n2=["status-04:plan-review", "bug"],
        n3=["status-04:plan-review"],
    )


def _publish(
    issues: dict[IssueKey, Fact[Any]], settings: dict[str, Any]
) -> list[tuple[GroupKey, list[IssueKey]]]:
    """Publish with the real selectors, contributors and columns.

    Returns:
        ``(group key, child keys)`` per top-level group.
    """
    state = StateView(
        issues=issues,
        row_facts={},
        global_facts={},
        memory={},
        sources={},
        cycles={},
        repo_fetched={},
        repo_errors={},
    )
    inputs = PublishInputs(
        state=state,
        registry=REGISTRY,
        config_error=None,
        settings=Settings(settings),
        options=HubOptions(),
        now=NOW,
    )
    registries = Registries(
        selectors=list(ROW_SELECTORS),
        contributors=list(CONTRIBUTORS),
        view_modes=VIEW_MODES,
        link_builders=[],
        grouper=FlatGrouper(),
        segments=[],
        columns=list(COLUMNS),
    )
    snapshot, _ = build_snapshot(inputs, registries)
    return [
        (group.key, [child.key for child in group.children])
        for group in snapshot.groups
    ]


def _keys(groups: list[tuple[GroupKey, list[IssueKey]]]) -> list[GroupKey]:
    return [key for key, _ in groups]


def test_label_only_issue_goes_into_label_group() -> None:
    groups = _publish(_default_issues(), {"view": {"extra_labels": ["bug"]}})
    assert groups[0] == (BUG_GROUP, [LABEL_ONLY])
    assert set(_keys(groups[1:])) == {ACTIVE, OTHER}


def test_no_chosen_label_gives_no_label_group() -> None:
    groups = _publish(_default_issues(), {"view": {"extra_labels": []}})
    assert set(_keys(groups)) == {ACTIVE, OTHER}


def test_view_all_gives_no_label_group() -> None:
    groups = _publish(
        _default_issues(),
        {"view_mode": "all", "view": {"extra_labels": ["bug"]}},
    )
    assert set(_keys(groups)) == {LABEL_ONLY, ACTIVE, OTHER}


def test_column_filter_excluding_label_removes_label_group() -> None:
    groups = _publish(
        _default_issues(),
        {"view": {"extra_labels": ["bug"]}, "column_filters": {"labels": ["bug"]}},
    )
    assert set(_keys(groups)) == {OTHER}


def test_show_toggle_hiding_the_row_removes_label_group() -> None:
    groups = _publish(
        _default_issues(),
        {"view": {"extra_labels": ["bug"]}, "filters": {"show_human": False}},
    )
    assert BUG_GROUP not in _keys(groups)
    assert LABEL_ONLY not in {key for _, children in groups for key in children}


def test_label_group_follows_favourites() -> None:
    issues = {
        **_default_issues(),
        **_issues(n4=["status-01:created", "favourite"]),
    }
    groups = _publish(issues, {"view": {"extra_labels": ["bug"]}})
    assert groups[0] == (FAVOURITES_KEY, [("owner/repo", 4)])
    assert groups[1] == (BUG_GROUP, [LABEL_ONLY])


def test_favourite_bug_issue_in_favourites_with_show_favourites_on() -> None:
    issues = _issues(n1=["status-01:created", "favourite", "bug"])
    groups = _publish(issues, {"view": {"extra_labels": ["bug"]}})
    assert groups == [(FAVOURITES_KEY, [LABEL_ONLY])]


def test_favourite_bug_issue_in_label_group_with_show_favourites_off() -> None:
    issues = _issues(n1=["status-01:created", "favourite", "bug"])
    groups = _publish(
        issues,
        {"view": {"extra_labels": ["bug"]}, "filters": {"show_favourites": False}},
    )
    assert groups == [(BUG_GROUP, [LABEL_ONLY])]
