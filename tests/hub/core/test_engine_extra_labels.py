"""Tests for hub.core.engine: ``set_extra_labels``."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from mcp_coder.hub.core.assess.status import StatusContributor
from mcp_coder.hub.core.engine import HubEngine
from mcp_coder.hub.core.model import Fact, GroupKey, IssueKey, RepoName
from mcp_coder.hub.core.results import SourceResult
from mcp_coder.hub.core.rows.base import RowSelector
from mcp_coder.hub.core.rows.extra_labels import EXTRA_LABELS, EXTRA_LABELS_SELECTOR
from tests.hub.builders import NOW, make_issue, make_registry
from tests.hub.fakes import EngineFactory, FakeSource, SnapshotRecorder

LABEL_ONLY: IssueKey = ("owner/repo", 1)
ACTIVE: IssueKey = ("owner/repo", 2)
BUG_GROUP: GroupKey = ("label:bug", 0)


def _start(factory: EngineFactory) -> tuple[HubEngine, FakeSource]:
    """Start an engine with a ``bug`` issue only ``extra_labels`` can pick.

    The ``active`` selector picks ``owner/repo#2`` only.
    """
    src = FakeSource(
        result=SourceResult(
            issues={
                LABEL_ONLY: Fact(
                    make_issue(1, labels=["status-01:created", "bug"]), NOW
                ),
                ACTIVE: Fact(make_issue(2, labels=["status-01:created"]), NOW),
            },
            repo_fetched={RepoName("repo"): NOW},
        )
    )
    active = RowSelector(
        "active",
        10,
        frozenset({"active", "all"}),
        lambda issues, *_: {key for key in issues if key == ACTIVE},
    )
    recorder = SnapshotRecorder()
    engine = factory(
        sources=[src],
        repos=make_registry("repo"),
        selectors=[active, EXTRA_LABELS_SELECTOR],
        contributors=[StatusContributor()],
        on_snapshot=recorder,
    )
    engine.start()
    recorder.wait(lambda s: any(r.key == ACTIVE for r in s.rows))
    return engine, src


def _stored(path: Path) -> Any:
    data = json.loads(path.read_text(encoding="utf-8"))
    return data.get("view", {}).get("extra_labels")


def test_set_extra_labels_stores_cleaned_list_and_republishes_without_poll(
    engine_factory: EngineFactory, tmp_path: Path
) -> None:
    engine, src = _start(engine_factory)
    polls = src.polls
    assert LABEL_ONLY not in {row.key for row in engine.snapshot.rows}

    assert engine.set_extra_labels(["bug", "BUG", "hub"]).result(5) is None
    assert _stored(tmp_path / "hub0.json") == ["bug", "hub"]
    snapshot = engine.snapshot
    row = next(r for r in snapshot.rows if r.key == LABEL_ONLY)
    assert row.selected_by == (EXTRA_LABELS,)
    first = snapshot.groups[0]
    assert first.key == BUG_GROUP
    assert [child.key for child in first.children] == [LABEL_ONLY]
    assert src.polls == polls


def test_set_extra_labels_empty_removes_label_group(
    engine_factory: EngineFactory, tmp_path: Path
) -> None:
    engine, src = _start(engine_factory)
    engine.set_extra_labels(["bug"]).result(5)
    polls = src.polls

    engine.set_extra_labels([]).result(5)
    assert _stored(tmp_path / "hub0.json") == []
    snapshot = engine.snapshot
    assert LABEL_ONLY not in {row.key for row in snapshot.rows}
    assert BUG_GROUP not in [group.key for group in snapshot.groups]
    assert src.polls == polls
