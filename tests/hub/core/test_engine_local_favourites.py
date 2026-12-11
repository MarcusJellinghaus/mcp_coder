"""Tests for hub.core.engine: ``set_local_favourite`` and pruning after a full publish."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from mcp_coder.hub.core.engine import HubEngine
from mcp_coder.hub.core.groups import FAVOURITES_KEY
from mcp_coder.hub.core.model import Fact, RepoName
from mcp_coder.hub.core.results import SourceResult
from mcp_coder.hub.core.rows.favourites import (
    LOCAL_FAVOURITES,
    LOCAL_FAVOURITES_SELECTOR,
)
from mcp_coder.hub.core.sources.pr_health import OPEN_PRS, OpenPrs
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
