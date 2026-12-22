"""Tests for hub.core.publish: favourites grouping in ``build_snapshot``."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import pytest

from mcp_coder.config.label_config import LabelCatalogue, load_label_catalogue
from mcp_coder.hub.core import publish
from mcp_coder.hub.core.assess import CONTRIBUTORS
from mcp_coder.hub.core.groups import FAVOURITES_KEY, FlatGrouper
from mcp_coder.hub.core.model import (
    Fact,
    IssueKey,
)
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.publish import (
    PublishInputs,
    Registries,
    build_snapshot,
)
from mcp_coder.hub.core.repos import RepoRegistry
from mcp_coder.hub.core.rows import ROW_SELECTORS
from mcp_coder.hub.core.settings import Settings
from mcp_coder.hub.core.state import StateView
from mcp_coder.hub.core.view_modes import VIEW_MODES
from mcp_coder.workflows.vscodeclaude.types import (
    StatusRow,
)
from tests.hub.builders import (
    NOW,
    make_catalogue,
    make_issue,
    make_registry,
    select_all,
)

REGISTRY = make_registry("repo")
KEY1 = ("owner/repo", 1)
KEY2 = ("owner/repo", 2)


@dataclass
class Calls:
    """Counts of the monkeypatched catalogue load and ``status_rows`` calls."""

    catalogue: int = 0
    status: int = 0
    rows: list[StatusRow] = field(default_factory=list)
    args: tuple[Any, ...] = ()
    kwargs: dict[str, Any] = field(default_factory=dict)


@pytest.fixture(name="calls")
def fixture_calls(monkeypatch: pytest.MonkeyPatch) -> Calls:
    """Replace the catalogue load and ``status_rows`` with counting fakes."""
    calls = Calls()

    def load() -> LabelCatalogue:
        calls.catalogue += 1
        return make_catalogue()

    def status_rows(*args: Any, **kwargs: Any) -> list[StatusRow]:
        calls.status += 1
        calls.args = args
        calls.kwargs = kwargs
        return list(calls.rows)

    monkeypatch.setattr(publish, "load_label_catalogue", load)
    monkeypatch.setattr(publish, "status_rows", status_rows)
    return calls


def _view(**overrides: Any) -> StateView:
    values: dict[str, Any] = {
        "issues": {},
        "row_facts": {},
        "global_facts": {},
        "memory": {},
        "sources": {},
        "cycles": {},
        "repo_fetched": {},
        "repo_errors": {},
    }
    values.update(overrides)
    return StateView(**values)


def _inputs(
    state: StateView,
    *,
    registry: RepoRegistry = REGISTRY,
    settings: Settings | None = None,
) -> PublishInputs:
    return PublishInputs(
        state=state,
        registry=registry,
        config_error=None,
        settings=settings if settings is not None else Settings({}),
        options=HubOptions(),
        now=NOW,
    )


def _registries(**overrides: Any) -> Registries:
    values: dict[str, Any] = {
        "selectors": [select_all()],
        "contributors": [],
        "view_modes": VIEW_MODES,
        "link_builders": [],
        "grouper": FlatGrouper(),
        "segments": [],
    }
    values.update(overrides)
    return Registries(**values)


def _favourite_publish(
    monkeypatch: pytest.MonkeyPatch,
    issues: dict[IssueKey, Fact[Any]],
    settings: Settings,
) -> list[tuple[IssueKey, list[IssueKey]]]:
    """Publish with the bundled catalogue; return ``(key, child keys)`` per group."""
    monkeypatch.setattr(publish, "load_label_catalogue", load_label_catalogue)
    registries = _registries(
        selectors=[select_all("everything", 5), *ROW_SELECTORS],
        contributors=list(CONTRIBUTORS),
    )
    snapshot, _ = build_snapshot(
        _inputs(_view(issues=issues), settings=settings), registries
    )
    return [
        (group.key, [child.key for child in group.children])
        for group in snapshot.groups
    ]


def test_favourite_lifted_into_first_group_despite_show_unassigned_off(
    calls: Calls, monkeypatch: pytest.MonkeyPatch
) -> None:
    del calls
    issues = {
        KEY1: Fact(make_issue(1, labels=["status-04:plan-review", "pinned"]), NOW),
        KEY2: Fact(make_issue(2, labels=["status-04:plan-review"]), NOW),
    }
    settings = Settings({"filters": {"show_unassigned": False}})
    groups = _favourite_publish(monkeypatch, issues, settings)
    assert groups == [(FAVOURITES_KEY, [KEY1])]


def test_no_favourites_group_without_favourite(
    calls: Calls, monkeypatch: pytest.MonkeyPatch
) -> None:
    del calls
    issues = {KEY2: Fact(make_issue(2, labels=["status-04:plan-review"]), NOW)}
    groups = _favourite_publish(monkeypatch, issues, Settings({}))
    assert groups == [(KEY2, [])]


def _show_favourites_publish(
    monkeypatch: pytest.MonkeyPatch, show_favourites: bool
) -> list[tuple[IssueKey, list[IssueKey]]]:
    """Publish an active favourite plus a label-only and a local-only favourite."""
    key3, key4 = ("owner/repo", 3), ("owner/repo", 4)
    issues = {
        KEY1: Fact(make_issue(1, labels=["status-04:plan-review", "pinned"]), NOW),
        KEY2: Fact(make_issue(2, labels=["status-04:plan-review"]), NOW),
        key3: Fact(make_issue(3, labels=["status-01:created", "pinned"]), NOW),
        key4: Fact(make_issue(4, labels=["status-01:created"]), NOW),
    }
    settings = Settings(
        {
            "filters": {"show_favourites": show_favourites},
            "favourites": {"local": ["owner/repo#4"]},
        }
    )
    monkeypatch.setattr(publish, "load_label_catalogue", load_label_catalogue)
    registries = _registries(
        selectors=list(ROW_SELECTORS), contributors=list(CONTRIBUTORS)
    )
    snapshot, _ = build_snapshot(
        _inputs(_view(issues=issues), settings=settings), registries
    )
    return [
        (group.key, [child.key for child in group.children])
        for group in snapshot.groups
    ]


def test_show_favourites_on_lifts_every_favourite(
    calls: Calls, monkeypatch: pytest.MonkeyPatch
) -> None:
    del calls
    groups = _show_favourites_publish(monkeypatch, True)
    assert groups[0][0] == FAVOURITES_KEY
    assert set(groups[0][1]) == {KEY1, ("owner/repo", 3), ("owner/repo", 4)}
    assert [key for key, _ in groups[1:]] == [KEY2]


def test_show_favourites_off_has_no_favourites_group(
    calls: Calls, monkeypatch: pytest.MonkeyPatch
) -> None:
    del calls
    groups = _show_favourites_publish(monkeypatch, False)
    assert FAVOURITES_KEY not in [key for key, _ in groups]
    assert {key for key, _ in groups} == {
        KEY1,
        KEY2,
        ("owner/repo", 3),
        ("owner/repo", 4),
    }
