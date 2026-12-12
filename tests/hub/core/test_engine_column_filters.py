"""Tests for hub.core.engine: ``set_column_filters`` saves and re-publishes."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from mcp_coder.hub.core.columns.basic import REPO_COLUMN
from mcp_coder.hub.core.engine import HubEngine
from mcp_coder.hub.core.results import SourceResult
from tests.hub.builders import issue_facts, make_registry
from tests.hub.conftest import EngineFactory, FakeSource, SnapshotRecorder

DORMANT = {"column_filters": {"gone": ["x"]}}


def _start(
    factory: EngineFactory, settings: dict[str, Any] | None = None
) -> tuple[HubEngine, FakeSource]:
    """Start an engine with one issue in repo ``a`` and one in ``b``."""
    src = FakeSource(
        result=SourceResult(
            issues=issue_facts(1, repo="owner/a") | issue_facts(2, repo="owner/b")
        )
    )
    recorder = SnapshotRecorder()
    engine = factory(
        sources=[src],
        repos=make_registry("a", "b"),
        columns=[REPO_COLUMN],
        settings=settings,
        on_snapshot=recorder,
    )
    engine.start()
    recorder.wait(lambda s: len(s.rows) == 2)
    return engine, src


def _stored(tmp_path: Path) -> Any:
    data = json.loads((tmp_path / "hub0.json").read_text(encoding="utf-8"))
    return data.get("column_filters")


def _repos(engine: HubEngine) -> list[str]:
    return sorted(row.repo_name for row in engine.snapshot.rows)


def test_set_column_filters_republishes_without_poll(
    engine_factory: EngineFactory,
) -> None:
    engine, src = _start(engine_factory)
    polls = src.polls
    assert engine.set_column_filters({"repo": ["b"]}).result(5) is None
    assert _repos(engine) == ["a"]
    assert engine.snapshot.column_filters == {"repo": ("b",)}
    assert src.polls == polls


def test_set_column_filters_persists(
    engine_factory: EngineFactory, tmp_path: Path
) -> None:
    engine, _ = _start(engine_factory)
    engine.set_column_filters({"repo": ["b"]}).result(5)
    assert _stored(tmp_path) == {"repo": ["b"]}


def test_empty_list_removes_the_column_key(
    engine_factory: EngineFactory, tmp_path: Path
) -> None:
    engine, _ = _start(engine_factory)
    engine.set_column_filters({"repo": ["b"]}).result(5)
    engine.set_column_filters({"repo": []}).result(5)
    assert _stored(tmp_path) == {}
    assert _repos(engine) == ["a", "b"]
    assert not engine.snapshot.column_filters


def test_dormant_filters_are_kept(
    engine_factory: EngineFactory, tmp_path: Path
) -> None:
    engine, _ = _start(engine_factory, settings=DORMANT)
    assert "gone" not in engine.snapshot.column_filters
    engine.set_column_filters({"repo": ["b"]}).result(5)
    assert _stored(tmp_path) == {"gone": ["x"], "repo": ["b"]}
    assert "gone" not in engine.snapshot.column_filters
    engine.set_column_filters({}).result(5)
    assert _stored(tmp_path) == {"gone": ["x"]}
    assert "gone" not in engine.snapshot.column_filters
    assert _repos(engine) == ["a", "b"]


def test_unregistered_column_is_not_stored(
    engine_factory: EngineFactory, tmp_path: Path
) -> None:
    engine, _ = _start(engine_factory)
    engine.set_column_filters({"title": ["x"]}).result(5)
    assert _stored(tmp_path) == {}
    assert not engine.snapshot.column_filters
