"""Tests for hub.core.render: render-ready cell values computed at publish."""

from __future__ import annotations

import dataclasses
from typing import Any

import pytest

from mcp_coder.hub.core import publish
from mcp_coder.hub.core.actions.base import Action, ActionContext
from mcp_coder.hub.core.assess.relations import RELATIONS, Relation
from mcp_coder.hub.core.columns import COLUMNS
from mcp_coder.hub.core.columns.base import ColumnSpec
from mcp_coder.hub.core.groups import FlatGrouper
from mcp_coder.hub.core.model import (
    CellMap,
    CellRender,
    LinkIndex,
    RowView,
    empty_snapshot,
)
from mcp_coder.hub.core.options import HubOptions
from mcp_coder.hub.core.publish import PublishInputs, Registries, build_snapshot
from mcp_coder.hub.core.render import (
    cell,
    make_finisher,
    relation_parts,
    render_cell,
    render_row,
    render_values,
)
from mcp_coder.hub.core.results import ActionResult
from mcp_coder.hub.core.settings import Settings
from mcp_coder.hub.core.state import StateView
from mcp_coder.hub.core.view_modes import VIEW_MODES
from tests.hub.conftest import (
    NOW,
    issue_facts,
    make_catalogue,
    make_registry,
    make_row,
    select_all,
)


def _spec(**overrides: Any) -> ColumnSpec:
    values: dict[str, Any] = {
        "id": "probe",
        "header": "Probe",
        "order": 1,
        "width": 50,
        "default_visible": True,
        "parts": frozenset({"sessions"}),
        "text": lambda row: f"text {row.title}",
        "sort_key": lambda row: (row.key[1], row.title),
        "background": lambda _row: "#112233",
        "tooltip": lambda _row: "tip",
        "filter_values": lambda row: [row.title, ""],
        "chip": lambda _row: "#445566",
        "link": lambda row: f"#{row.key[1]}",
    }
    values.update(overrides)
    return ColumnSpec(**values)


def _plain_row(**overrides: Any) -> RowView:
    """Return a row whose ``render`` is empty (as built before the render stage)."""
    return dataclasses.replace(make_row(**overrides), render={})


def test_render_cell_copies_the_spec_values() -> None:
    row = _plain_row(title="T")
    assert render_cell(_spec(), row, dimmed=False) == CellRender(
        text="text T",
        colour="#112233",
        grey=False,
        sort_key=(1, "T"),
        filter_values=("T", ""),
        link="#1",
        chip="#445566",
    )


@pytest.mark.parametrize("background", ["", None])
def test_render_cell_without_background_has_no_colour(background: str | None) -> None:
    spec = _spec(background=lambda _row: background)
    assert render_cell(spec, _plain_row(), dimmed=False).colour is None


def test_render_cell_without_optional_functions() -> None:
    spec = _spec(filter_values=None, chip=None, link=None)
    value = render_cell(spec, _plain_row(), dimmed=False)
    assert (value.filter_values, value.chip, value.link) == (None, None, None)


def test_render_cell_empty_link_and_chip_are_none() -> None:
    spec = _spec(chip=lambda _row: "", link=lambda _row: "")
    value = render_cell(spec, _plain_row(), dimmed=False)
    assert (value.chip, value.link) == (None, None)


@pytest.mark.parametrize(
    ("dimmed", "stale", "grey"),
    [
        (True, frozenset(), True),
        (False, frozenset({"sessions"}), True),
        (False, frozenset({"issue"}), False),
        (False, frozenset(), False),
    ],
)
def test_render_cell_grey(dimmed: bool, stale: frozenset[str], grey: bool) -> None:
    row = _plain_row(stale=stale)
    assert render_cell(_spec(), row, dimmed=dimmed).grey is grey


def test_render_values_keyed_by_column_id() -> None:
    specs = [_spec(id="a"), _spec(id="b", text=lambda _row: "b")]
    values = render_values(_plain_row(), specs, dimmed=False)
    assert list(values) == ["a", "b"]
    assert values["b"].text == "b"


def test_relation_parts_joins_symbols_in_order() -> None:
    relations = (
        Relation("↳", ("owner/repo", 2), "↳ sub-issue of #2"),
        Relation("⇢", ("owner/repo", 3), "⇢ blocked by #3"),
    )
    row = _plain_row(cells=CellMap({RELATIONS.name: relations}))
    assert relation_parts(row) == ("↳⇢", ("↳ sub-issue of #2", "⇢ blocked by #3"))


def test_relation_parts_empty_without_relations() -> None:
    assert relation_parts(_plain_row()) == ("", ())


def test_cell_returns_the_stored_value() -> None:
    spec = _spec()
    stored = CellRender("stored", None, False, 0, None, None, None)
    row = dataclasses.replace(_plain_row(), render={spec.id: stored})
    assert cell(row, spec) is stored


def test_cell_falls_back_to_computing_a_missing_column() -> None:
    spec = _spec()
    row = _plain_row(title="T", dimmed=True)
    value = cell(row, spec)
    assert value.text == "text T"
    assert value.grey is True


def test_make_finisher_sets_dimmed_and_render_in_one_row() -> None:
    relations = (Relation("⇠", ("owner/repo", 4), "⇠ blocks #4"),)
    row = _plain_row(cells=CellMap({RELATIONS.name: relations}))
    finished = make_finisher([_spec()])(row, True)
    assert finished.dimmed is True
    assert set(finished.render) == {"probe"}
    assert finished.render["probe"].grey is True
    assert (finished.relation_prefix, finished.relation_lines) == (
        "⇠",
        ("⇠ blocks #4",),
    )


def test_render_fields_do_not_take_part_in_equality() -> None:
    row = _plain_row()
    finished = make_finisher([_spec()])(row, False)
    assert finished.render != row.render
    assert finished == row


def test_render_row_uses_the_row_dimmed_flag() -> None:
    row = _plain_row(dimmed=True)
    rendered = render_row(row, [_spec()])
    assert rendered.dimmed is True
    assert rendered.render["probe"].grey is True


def test_make_row_carries_every_registered_column() -> None:
    assert set(make_row().render) == {spec.id for spec in COLUMNS}


# --- inline action ------------------------------------------------------------


def _noop(ctx: ActionContext, row: RowView | None) -> ActionResult:
    del ctx, row
    return ActionResult(ok=True)


def _row_action(action_id: str, order: int, *, inline: bool = True) -> Action:
    return Action(
        action_id,
        action_id,
        order,
        "row",
        applies=lambda *_: True,
        run=_noop,
        inline=inline,
    )


def test_make_finisher_sets_the_lowest_order_inline_action_id() -> None:
    actions = [
        _row_action("late", 20),
        _row_action("early", 10),
        _row_action("m", 1, inline=False),
    ]
    provisional = empty_snapshot(VIEW_MODES[0], NOW)
    finished = make_finisher([_spec()], actions, provisional)(_plain_row(), False)
    assert finished.inline_action == "early"


def test_make_finisher_sets_none_without_an_applicable_inline_action() -> None:
    actions = [_row_action("m", 1, inline=False)]
    provisional = empty_snapshot(VIEW_MODES[0], NOW)
    row = _plain_row(inline_action="stale")
    finished = make_finisher([_spec()], actions, provisional)(row, False)
    assert finished.inline_action is None


def test_make_finisher_never_asks_non_inline_actions() -> None:
    def refuse(*_: object) -> bool:
        raise AssertionError("applies of a non-inline action was called")

    plain = dataclasses.replace(_row_action("m", 1, inline=False), applies=refuse)
    actions = [plain, _row_action("merge", 10)]
    provisional = empty_snapshot(VIEW_MODES[0], NOW)
    finished = make_finisher([_spec()], actions, provisional)(_plain_row(), False)
    assert finished.inline_action == "merge"


@pytest.mark.parametrize("inline", ["merge", None])
def test_render_row_keeps_the_inline_action(inline: str | None) -> None:
    row = make_row(inline_action=inline)
    assert render_row(row, COLUMNS).inline_action == inline


# --- build_snapshot -----------------------------------------------------------


def _state() -> StateView:
    return StateView(
        issues=issue_facts(1, 2),
        row_facts={},
        global_facts={},
        memory={},
        sources={},
        cycles={},
        repo_fetched={},
        repo_errors={},
    )


def _publish(monkeypatch: pytest.MonkeyPatch, view_mode: str) -> tuple[RowView, ...]:
    monkeypatch.setattr(publish, "load_label_catalogue", make_catalogue)
    monkeypatch.setattr(publish, "status_rows", lambda *_a, **_k: [])
    monkeypatch.setattr(
        publish,
        "build_links",
        lambda *_a: LinkIndex(next_to_pick=frozenset({("owner/repo", 1)})),
    )
    inputs = PublishInputs(
        state=_state(),
        registry=make_registry("repo"),
        config_error=None,
        settings=Settings({"view_mode": view_mode}),
        options=HubOptions(),
        now=NOW,
    )
    registries = Registries(
        selectors=[select_all(scopes=("active", "groups", "all"))],
        contributors=[],
        view_modes=VIEW_MODES,
        link_builders=[],
        grouper=FlatGrouper(),
        segments=[],
        columns=COLUMNS,
    )
    snapshot, _ = build_snapshot(inputs, registries)
    return snapshot.scope_rows


def test_build_snapshot_renders_every_registered_column(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rows = _publish(monkeypatch, "active")
    assert len(rows) == 2
    for row in rows:
        assert set(row.render) == {spec.id for spec in COLUMNS}


def test_build_snapshot_grey_follows_dimmed(monkeypatch: pytest.MonkeyPatch) -> None:
    rows = _publish(monkeypatch, "next_in_groups")
    dimmed = {row.key: row.dimmed for row in rows}
    assert dimmed == {("owner/repo", 1): False, ("owner/repo", 2): True}
    for row in rows:
        assert all(value.grey is row.dimmed for value in row.render.values())
