"""Tests for hub.core.engine: ``set_local_favourite`` and pruning after a full publish."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from mcp_coder.hub.core.actions.favourites import ADD_FAVOURITE, REMOVE_FAVOURITE
from mcp_coder.hub.core.columns.basic import LOCAL_FAVOURITE_MARKER, TITLE_COLUMN
from mcp_coder.hub.core.engine import HubEngine
from mcp_coder.hub.core.groups import FAVOURITES_KEY, PR_GROUP_KEY
from mcp_coder.hub.core.model import Fact, GroupKey, HubSnapshot, IssueKey, RepoName
from mcp_coder.hub.core.results import SourceResult
from mcp_coder.hub.core.rows.favourites import (
    LOCAL_FAVOURITES,
    LOCAL_FAVOURITES_SELECTOR,
)
from mcp_coder.hub.core.sources.pr_health import (
    OPEN_PRS,
    UNLINKED_PRS,
    OpenPrs,
    PrRowData,
)
from tests.hub.conftest import (
    NOW,
    EngineFactory,
    FakeSource,
    SnapshotRecorder,
    issue_facts,
    make_issue,
    make_registry,
    select_all,
    wait_for,
)

KEY_1 = ("owner/a", 1)


def _source(open_prs: frozenset[int] = frozenset()) -> FakeSource:
    """Return a source with open ``owner/a#1``, closed ``owner/a#2``, both repos fetched.

    ``owner/a``'s open-PR list was fetched and holds ``open_prs``.
    """
    closed = {("owner/a", 2): Fact(make_issue(2, repo="owner/a", state="closed"), NOW)}
    open_numbers = {"owner/a": open_prs}
    return FakeSource(
        result=SourceResult(
            issues=issue_facts(1, repo="owner/a")
            | closed
            | issue_facts(5, repo="owner/b"),
            global_facts={OPEN_PRS: Fact(OpenPrs((), open_numbers), NOW)},
            repo_fetched={RepoName("a"): NOW, RepoName("b"): NOW},
        )
    )


def _start(
    factory: EngineFactory,
    settings: dict[str, Any] | None = None,
    open_prs: frozenset[int] = frozenset(),
) -> tuple[HubEngine, FakeSource]:
    """Start an engine on repos ``a`` and ``b``; wait for the fetched rows."""
    src = _source(open_prs)
    recorder = SnapshotRecorder()
    engine = factory(
        sources=[src],
        repos=make_registry("a", "b"),
        selectors=[select_all(), LOCAL_FAVOURITES_SELECTOR],
        settings=settings,
        on_snapshot=recorder,
    )
    engine.start()
    recorder.wait(
        lambda s: bool(s.rows) and s.repos[RepoName("a")].last_fetched is not None
    )
    return engine, src


def _stored(path: Path) -> Any:
    data = json.loads(path.read_text(encoding="utf-8"))
    return data.get("favourites", {}).get("local")


def test_set_local_favourite_stores_and_republishes_without_poll(
    engine_factory: EngineFactory, tmp_path: Path
) -> None:
    engine, src = _start(engine_factory)
    polls = src.polls
    assert engine.set_local_favourite(KEY_1, True).result(5) is None
    assert _stored(tmp_path / "hub0.json") == ["owner/a#1"]
    row = next(r for r in engine.snapshot.rows if r.key == KEY_1)
    assert LOCAL_FAVOURITES in row.selected_by
    first = engine.snapshot.groups[0]
    assert first.key == FAVOURITES_KEY
    assert [child.key for child in first.children] == [KEY_1]
    assert src.polls == polls


def test_set_local_favourite_off_removes_entry(
    engine_factory: EngineFactory, tmp_path: Path
) -> None:
    engine, _ = _start(engine_factory, settings={"favourites": {"local": ["a/b#9"]}})
    engine.set_local_favourite(KEY_1, True).result(5)
    engine.set_local_favourite(KEY_1, False).result(5)
    assert _stored(tmp_path / "hub0.json") == ["a/b#9"]
    row = next(r for r in engine.snapshot.rows if r.key == KEY_1)
    assert LOCAL_FAVOURITES not in row.selected_by


def test_prune_removes_closed_and_missing_keeps_hidden_repo(
    engine_factory: EngineFactory, tmp_path: Path
) -> None:
    stored = ["owner/a#1", "owner/a#2", "owner/a#3", "owner/b#6", "other/x#1"]
    _start(
        engine_factory,
        settings={
            "favourites": {"local": stored},
            "repos": {"b": {"show": False}},
        },
    )
    path = tmp_path / "hub0.json"
    wait_for(lambda: _stored(path) == ["owner/a#1", "owner/b#6", "other/x#1"])


def test_prune_keeps_open_pr_entry(
    engine_factory: EngineFactory, tmp_path: Path
) -> None:
    stored = ["owner/a#7", "owner/a#8"]
    _start(
        engine_factory,
        settings={"favourites": {"local": stored}},
        open_prs=frozenset({7}),
    )
    path = tmp_path / "hub0.json"
    wait_for(lambda: _stored(path) == ["owner/a#7"])


def test_prune_writes_nothing_when_nothing_changed(
    engine_factory: EngineFactory, tmp_path: Path
) -> None:
    engine, _ = _start(
        engine_factory, settings={"favourites": {"local": ["owner/a#1"]}}
    )
    path = tmp_path / "hub0.json"
    assert _stored(path) == ["owner/a#1"]
    path.unlink()
    engine.refresh("src").result(5)
    assert not path.exists()
    assert engine.settings.get("favourites.local") == ["owner/a#1"]


def test_restart_lists_the_favourite(
    engine_factory: EngineFactory, tmp_path: Path
) -> None:
    first, _ = _start(engine_factory)
    first.set_local_favourite(KEY_1, True).result(5)
    saved = json.loads((tmp_path / "hub0.json").read_text(encoding="utf-8"))
    second, _ = _start(engine_factory, settings=saved)
    wait_for(
        lambda: any(
            LOCAL_FAVOURITES in r.selected_by
            for r in second.snapshot.rows
            if r.key == KEY_1
        )
    )


PR_7 = ("owner/a", 7)


def _pr_data(selected_by: tuple[str, ...]) -> PrRowData:
    return PrRowData(
        key=PR_7,
        title="PR 7",
        url="https://github.com/owner/a/pull/7",
        author="alice",
        assignees=(),
        draft=False,
        head_branch="fix-7",
        selected_by=selected_by,
        for_issues=(),
        health=None,
        error=None,
    )


def _start_with_pr(
    factory: EngineFactory,
    selected_by: tuple[str, ...],
    settings: dict[str, Any] | None = None,
) -> HubEngine:
    """Start an engine whose ``OPEN_PRS`` fact holds open ``owner/a`` PR 7."""
    src = FakeSource(
        result=SourceResult(
            issues=issue_facts(1, repo="owner/a"),
            global_facts={
                OPEN_PRS: Fact(
                    OpenPrs((_pr_data(selected_by),), {"owner/a": frozenset({7})}),
                    NOW,
                )
            },
            repo_fetched={RepoName("a"): NOW, RepoName("b"): NOW},
        )
    )
    recorder = SnapshotRecorder()
    engine = factory(
        sources=[src],
        repos=make_registry("a", "b"),
        selectors=[select_all(), LOCAL_FAVOURITES_SELECTOR],
        columns=[TITLE_COLUMN],
        settings=settings,
        on_snapshot=recorder,
    )
    engine.start()
    recorder.wait(lambda s: any(r.key == KEY_1 for r in s.rows))
    return engine


def _group_of(snapshot: HubSnapshot, key: IssueKey) -> GroupKey | None:
    for group in snapshot.groups:
        if any(child.key == key for child in group.children):
            return group.key
    return None


def test_favourite_toggle_on_pr_row_republishes_without_poll(
    engine_factory: EngineFactory,
) -> None:
    engine = _start_with_pr(engine_factory, (UNLINKED_PRS,))
    assert _group_of(engine.snapshot, PR_7) == PR_GROUP_KEY

    engine.set_local_favourite(PR_7, True).result(5)
    snapshot = engine.snapshot
    row = next(r for r in snapshot.rows if r.key == PR_7)
    assert row.render["title"].text.startswith(LOCAL_FAVOURITE_MARKER)
    assert _group_of(snapshot, PR_7) == FAVOURITES_KEY
    assert PR_GROUP_KEY not in [group.key for group in snapshot.groups]
    assert ADD_FAVOURITE.applies(row, None, snapshot) is False
    assert REMOVE_FAVOURITE.applies(row, None, snapshot) is True

    engine.set_local_favourite(PR_7, False).result(5)
    snapshot = engine.snapshot
    row = next(r for r in snapshot.rows if r.key == PR_7)
    assert not row.render["title"].text.startswith(LOCAL_FAVOURITE_MARKER)
    assert _group_of(snapshot, PR_7) == PR_GROUP_KEY
    assert ADD_FAVOURITE.applies(row, None, snapshot) is True
    assert REMOVE_FAVOURITE.applies(row, None, snapshot) is False


def test_removing_favourite_only_pr_row_drops_it(
    engine_factory: EngineFactory,
) -> None:
    engine = _start_with_pr(
        engine_factory,
        (),
        settings={"favourites": {"local": ["owner/a#7"]}, "prs": {"unlinked": "none"}},
    )
    wait_for(lambda: any(r.key == PR_7 for r in engine.snapshot.rows))

    engine.set_local_favourite(PR_7, False).result(5)
    snapshot = engine.snapshot
    assert PR_7 not in {row.key for row in snapshot.rows}
    assert PR_7 not in {row.key for row in snapshot.scope_rows}
