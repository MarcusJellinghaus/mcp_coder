"""Tests for hub.core.engine_publish: pruning ``prs.comments_handled`` after a full publish."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from mcp_coder.hub.core.engine import HubEngine
from mcp_coder.hub.core.model import Fact, RepoName
from mcp_coder.hub.core.results import SourceResult
from mcp_coder.hub.core.sources.pr_health import OPEN_PRS, OpenPrs
from tests.hub.builders import NOW, issue_facts, make_registry, select_all
from tests.hub.fakes import EngineFactory, FakeSource, SnapshotRecorder, wait_for

T1 = "2026-12-18T10:00:00+00:00"
T2 = "2026-12-18T11:00:00+00:00"


def _start(factory: EngineFactory, stored: dict[str, str]) -> HubEngine:
    """Start an engine whose ``owner/a`` open-PR list holds PR 7; ``owner/b`` has none fetched."""
    src = FakeSource(
        result=SourceResult(
            issues=issue_facts(1, repo="owner/a"),
            global_facts={
                OPEN_PRS: Fact(OpenPrs((), {"owner/a": frozenset({7})}), NOW)
            },
            repo_fetched={RepoName("a"): NOW, RepoName("b"): NOW},
        )
    )
    recorder = SnapshotRecorder()
    engine = factory(
        sources=[src],
        repos=make_registry("a", "b"),
        selectors=[select_all()],
        settings={"prs": {"comments_handled": stored}},
        on_snapshot=recorder,
    )
    engine.start()
    recorder.wait(
        lambda s: bool(s.rows) and s.repos[RepoName("a")].last_fetched is not None
    )
    return engine


def _stored(path: Path) -> Any:
    data = json.loads(path.read_text(encoding="utf-8"))
    return data.get("prs", {}).get("comments_handled")


def test_full_publish_drops_closed_pr_keeps_others(
    engine_factory: EngineFactory, tmp_path: Path
) -> None:
    stored = {"owner/a#7": T1, "owner/a#8": T2, "owner/b#3": T1}
    _start(engine_factory, stored)
    path = tmp_path / "hub0.json"
    wait_for(lambda: _stored(path) == {"owner/a#7": T1, "owner/b#3": T1})


def test_prune_writes_nothing_when_nothing_changed(
    engine_factory: EngineFactory, tmp_path: Path
) -> None:
    engine = _start(engine_factory, {"owner/a#7": T1})
    path = tmp_path / "hub0.json"
    assert _stored(path) == {"owner/a#7": T1}
    path.unlink()
    engine.refresh("src").result(5)
    assert not path.exists()
    assert engine.settings.get("prs.comments_handled") == {"owner/a#7": T1}
