"""Tests for hub.core.publish.reuse_previous: object reuse across publishes."""

from __future__ import annotations

import dataclasses

from mcp_coder.hub.core.groups import leaf
from mcp_coder.hub.core.model import Fact, GroupNode, HubSnapshot, RowView
from mcp_coder.hub.core.publish import reuse_previous
from mcp_coder.hub.core.results import SourceResult
from tests.hub.builders import (
    DEFAULT_REPO,
    NOW,
    issue_facts,
    make_row,
    make_snapshot,
    part_cell,
)
from tests.hub.fakes import EngineFactory, FakeClock, FakeSource, SnapshotRecorder

K1 = (DEFAULT_REPO, 1)
K2 = (DEFAULT_REPO, 2)
K3 = (DEFAULT_REPO, 3)
K9 = (DEFAULT_REPO, 9)


def _rows(*numbers: int, title: str = "") -> tuple[RowView, ...]:
    return tuple(
        make_row(key=(DEFAULT_REPO, n), title=title or f"Issue {n}") for n in numbers
    )


def _grouped(rows: tuple[RowView, ...]) -> HubSnapshot:
    """Return a snapshot with one node headed by ``rows[0]``, the rest as children."""
    node = GroupNode(
        key=rows[0].key,
        label=rows[0].title,
        row=rows[0],
        children=[leaf(row) for row in rows[1:]],
        summary=None,
    )
    return make_snapshot(rows=rows, groups=(node,))


def _nested(rows: tuple[RowView, ...]) -> HubSnapshot:
    """Return a snapshot with a label-only group → ``rows[0]`` → leaves ``rows[1:]``."""
    inner = GroupNode(
        key=rows[0].key,
        label=rows[0].title,
        row=rows[0],
        children=[leaf(row) for row in rows[1:]],
        summary=None,
    )
    top = GroupNode(key=K9, label="#9 Epic", row=None, children=[inner], summary=None)
    return make_snapshot(rows=rows, groups=(top,))


def test_unchanged_rows_are_previous_objects() -> None:
    prev = make_snapshot(rows=_rows(1, 2))
    changed = make_row(key=K2, title="changed")
    new = make_snapshot(rows=(make_row(key=K1, title="Issue 1"), changed))
    result = reuse_previous(prev, new)
    assert result.scope_rows[0] is prev.scope_rows[0]
    assert result.rows[0] is prev.rows[0]
    assert result.scope_rows[1] is changed
    assert result.rows[1] is changed


def test_all_nodes_equal_reuses_groups() -> None:
    prev = make_snapshot(rows=_rows(1, 2))
    new = make_snapshot(rows=_rows(1, 2))
    result = reuse_previous(prev, new)
    assert result.groups is prev.groups


def test_changed_child_builds_new_groups_with_reused_rows() -> None:
    prev = _grouped(_rows(1, 2, 3))
    changed = make_row(key=K3, title="changed")
    new = _grouped((*_rows(1, 2), changed))
    result = reuse_previous(prev, new)
    assert result.groups is not prev.groups
    node = result.groups[0]
    assert node.row is prev.scope_rows[0]
    assert node.children[0].row is prev.scope_rows[1]
    assert node.children[1].row is changed


def test_equal_nested_trees_reuse_groups() -> None:
    prev = _nested(_rows(1, 2, 3))
    result = reuse_previous(prev, _nested(_rows(1, 2, 3)))
    assert result.groups is prev.groups


def test_changed_nested_row_reuses_equal_rows_at_depth_two() -> None:
    prev = _nested(_rows(1, 2, 3))
    changed = make_row(key=K3, title="changed")
    result = reuse_previous(prev, _nested((*_rows(1, 2), changed)))
    assert result.groups is not prev.groups
    inner = result.groups[0].children[0]
    assert inner.row is prev.scope_rows[0]
    assert inner.children[0].row is prev.scope_rows[1]
    assert inner.children[1].row is changed


def test_other_header_row_builds_new_groups() -> None:
    prev = _grouped(_rows(1, 2))
    rows = _rows(1, 2)
    swapped = GroupNode(
        key=K1, label="Issue 1", row=rows[1], children=[leaf(rows[0])], summary=None
    )
    result = reuse_previous(prev, make_snapshot(rows=rows, groups=(swapped,)))
    assert result.groups is not prev.groups
    assert result.groups[0].row is prev.scope_rows[1]


def test_header_row_dropped_builds_new_groups() -> None:
    prev = _grouped(_rows(1, 2))
    rows = _rows(1, 2)
    label_only = GroupNode(
        key=K1,
        label="Issue 1",
        row=None,
        children=[leaf(row) for row in rows],
        summary=None,
    )
    result = reuse_previous(prev, make_snapshot(rows=rows, groups=(label_only,)))
    assert result.groups is not prev.groups
    assert result.groups[0].row is None
    assert result.groups[0].children[0].row is prev.scope_rows[0]


def test_result_equals_new_field_by_field() -> None:
    prev = _grouped(_rows(1, 2, 3))
    new = dataclasses.replace(
        _grouped((*_rows(1, 2), make_row(key=K3, title="changed"))),
        rows=_rows(1, 2),
    )
    result = reuse_previous(prev, new)
    for f in dataclasses.fields(HubSnapshot):
        assert getattr(result, f.name) == getattr(new, f.name), f.name


def test_engine_reuses_groups_without_state_change(
    engine_factory: EngineFactory,
) -> None:
    src = FakeSource(
        result=SourceResult(
            issues=issue_facts(1, 2), facts={K1: Fact("a", NOW), K2: Fact("b", NOW)}
        )
    )
    recorder = SnapshotRecorder()
    engine = engine_factory(
        sources=[src],
        contributors=[part_cell("src")],
        on_snapshot=recorder,
        clock=FakeClock(),
    )
    engine.start()
    recorder.wait(lambda s: len(s.scope_rows) == 2)
    engine.set_view_mode(engine.snapshot.view_mode.id).result(5)
    first = engine.snapshot
    engine.set_view_mode(first.view_mode.id).result(5)
    second = engine.snapshot
    assert second is not first
    assert len(first.groups) == 2
    assert second.groups is first.groups
    assert all(a is b for a, b in zip(second.scope_rows, first.scope_rows, strict=True))
