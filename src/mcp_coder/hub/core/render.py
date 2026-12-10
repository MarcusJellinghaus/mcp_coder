"""Render stage: render-ready cell values, computed once per snapshot.

Runs right after the highlight stage (``apply_highlight(..., finish=...)``) so
the UI thread only looks values up. ``ColumnSpec`` is imported for typing only:
``columns.basic`` imports ``publish``, which imports this module.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Callable, Sequence
from typing import TYPE_CHECKING

from .actions.base import Action, inline_action
from .assess.relations import RELATIONS
from .model import CellRender, HubSnapshot, RowView

if TYPE_CHECKING:
    from .columns.base import ColumnSpec

__all__ = [
    "cell",
    "make_finisher",
    "relation_parts",
    "render_cell",
    "render_row",
    "render_values",
]


def render_cell(spec: ColumnSpec, row: RowView, dimmed: bool) -> CellRender:
    """Return the render-ready values of ``spec`` for ``row``.

    ``grey`` is set for a dimmed row or when the column reads a stale part;
    empty backgrounds, links and chips become ``None``.
    """
    chip = spec.chip(row) if spec.chip is not None else None
    link = spec.link(row) if spec.link is not None else None
    values = tuple(spec.filter_values(row)) if spec.filter_values is not None else None
    return CellRender(
        text=spec.text(row),
        colour=spec.background(row) or None,
        grey=dimmed or bool(row.stale & spec.parts),
        sort_key=spec.sort_key(row),
        filter_values=values,
        link=link or None,
        chip=chip or None,
    )


def render_values(
    row: RowView, columns: Sequence[ColumnSpec], dimmed: bool
) -> dict[str, CellRender]:
    """Return ``{column id: CellRender}`` for every column of ``columns``."""
    return {spec.id: render_cell(spec, row, dimmed) for spec in columns}


def relation_parts(row: RowView) -> tuple[str, tuple[str, ...]]:
    """Return the joined relation symbols and the relation text lines.

    Returns:
        ``("", ())`` for a row without relations.
    """
    relations = row.cells.get(RELATIONS) or ()
    return (
        "".join(relation.symbol for relation in relations),
        tuple(relation.text for relation in relations),
    )


def make_finisher(
    columns: Sequence[ColumnSpec],
    actions: Sequence[Action] = (),
    snapshot: HubSnapshot | None = None,
) -> Callable[[RowView, bool], RowView]:
    """Return the highlight stage's finisher for ``columns``.

    The finisher sets ``dimmed``, ``render``, ``relation_prefix``,
    ``relation_lines`` and ``inline_action`` in a single
    ``dataclasses.replace``. With ``actions`` and ``snapshot``,
    ``inline_action`` is the id of the applicable inline row action with the
    lowest ``order`` (``None`` without one); otherwise the row keeps its own.
    Only inline row actions are asked ``applies``: it runs per row, and the
    provisional ``snapshot`` has no rows.
    """
    fixed = tuple(columns)
    resolve = bool(actions) and snapshot is not None
    candidates = tuple(a for a in actions if a.inline and a.scope == "row")

    def finish(row: RowView, dimmed: bool) -> RowView:
        prefix, lines = relation_parts(row)
        inline = row.inline_action
        if resolve and snapshot is not None:
            action = inline_action(candidates, row, snapshot)
            inline = action.id if action is not None else None
        return dataclasses.replace(
            row,
            dimmed=dimmed,
            render=render_values(row, fixed, dimmed),
            relation_prefix=prefix,
            relation_lines=lines,
            inline_action=inline,
        )

    return finish


def render_row(row: RowView, columns: Sequence[ColumnSpec]) -> RowView:
    """Return ``row`` with its render values for ``columns``, keeping ``dimmed``."""
    return make_finisher(columns)(row, row.dimmed)


def cell(row: RowView, spec: ColumnSpec) -> CellRender:
    """Return the stored render values of ``spec``; compute them when missing.

    Production rows carry every registered column; the fallback covers
    hand-built rows and columns outside the registry.
    """
    stored = row.render.get(spec.id)
    if stored is not None:
        return stored
    return render_cell(spec, row, row.dimmed)
