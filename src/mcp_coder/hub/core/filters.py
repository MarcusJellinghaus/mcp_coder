"""Filter stage: Show toggles and column filters hide rows; they never grey them.

Show bot / human / unassigned are three predicates. ``show_favourites`` is the
Pinned & starred group switch: on, pinned and starred rows pass every Show
button; off, there is no group and they are checked like any row.
Show unassigned never hides a row with attention red or higher.
Column filters map a filterable column id to its *excluded* values (``""`` =
no value, "(Blanks)"); a row passes a column filter while at least one of its
values is not excluded. A stored column id without a registered filterable
column is dormant: ignored by the filter stage, kept on save.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import asdict, dataclass
from typing import TYPE_CHECKING

from .model import Attention, RowView
from .rows.favourites import is_favourite
from .settings import Settings

if TYPE_CHECKING:
    from .columns.base import ColumnSpec

ValueFn = Callable[[RowView], Sequence[str]]
COLUMN_FILTERS_KEY = "column_filters"
"""Key of the column filters in ``hub.json``."""


@dataclass(frozen=True)
class Filters:
    """The Show toggles plus the Pinned & starred group switch.

    A row must pass each Show toggle; with ``show_favourites`` on, pinned and
    starred rows pass them all.
    """

    show_bot: bool = True
    show_human: bool = True
    show_unassigned: bool = True
    show_favourites: bool = True

    @classmethod
    def from_settings(cls, settings: Settings) -> Filters:
        """Read ``filters.show_*`` from the settings (defaults: all on).

        Returns:
            The saved toggles.
        """
        return cls(
            show_bot=bool(settings.get("filters.show_bot", True)),
            show_human=bool(settings.get("filters.show_human", True)),
            show_unassigned=bool(settings.get("filters.show_unassigned", True)),
            show_favourites=bool(settings.get("filters.show_favourites", True)),
        )

    def to_dict(self) -> dict[str, bool]:
        """Return the toggles keyed as under ``filters`` in ``hub.json``."""
        return asdict(self)


def filterable_columns(columns: Iterable[ColumnSpec]) -> dict[str, ValueFn]:
    """Return ``{column id: filter_values}`` of the columns that have one."""
    return {
        spec.id: spec.filter_values
        for spec in columns
        if spec.filter_values is not None
    }


def row_passes(
    row: RowView,
    column_filters: Mapping[str, AbstractSet[str]],
    columns: Mapping[str, ValueFn],
) -> bool:
    """Return whether, per filtered column, at least one row value is not excluded.

    A row without values counts as ``""``; a filter for a column id missing from
    ``columns`` (dormant) is ignored.
    """
    for column_id, excluded in column_filters.items():
        values_of = columns.get(column_id)
        if values_of is None:
            continue
        values = values_of(row) or ("",)
        if all(value in excluded for value in values):
            return False
    return True


def distinct_values(rows: Iterable[RowView], spec: ColumnSpec) -> Counter[str]:
    """Count rows per value of ``spec``; a row counts once per distinct value.

    Reads the row's render values when present, else calls ``spec.filter_values``.

    Returns:
        The row count per value, ``""`` for rows without a value; empty when
        the column has no filter.
    """
    counts: Counter[str] = Counter()
    if spec.filter_values is None:
        return counts
    for row in rows:
        rendered = row.render.get(spec.id)
        values: Sequence[str] | None = (
            rendered.filter_values if rendered is not None else None
        )
        if values is None:
            values = spec.filter_values(row)
        counts.update(set(values or ("",)))
    return counts


def clean_column_filters(raw: object) -> dict[str, tuple[str, ...]]:
    """Validate a hand-editable ``column_filters`` value.

    Keeps string keys whose value is a list or tuple; of each value only the
    strings, sorted and without duplicates. Entries left empty are dropped.

    Returns:
        The valid filters; ``{}`` when ``raw`` is not a mapping.
    """
    if not isinstance(raw, Mapping):
        return {}
    cleaned: dict[str, tuple[str, ...]] = {}
    for column_id, excluded in raw.items():
        if not isinstance(column_id, str) or not isinstance(excluded, (list, tuple)):
            continue
        values = tuple(sorted({value for value in excluded if isinstance(value, str)}))
        if values:
            cleaned[column_id] = values
    return cleaned


def merge_column_filters(
    old: object, new: Mapping[str, Sequence[str]], ids: AbstractSet[str]
) -> dict[str, list[str]]:
    """Replace the entries of ``ids`` with ``new``; keep every other (dormant) entry.

    An id of ``ids`` missing from ``new`` is cleared; ids of ``new`` outside
    ``ids`` are ignored.

    Returns:
        The filters to store under ``column_filters``.
    """
    kept = {
        column_id: values
        for column_id, values in clean_column_filters(old).items()
        if column_id not in ids
    }
    fresh = {
        column_id: values
        for column_id, values in clean_column_filters(new).items()
        if column_id in ids
    }
    return {column_id: list(values) for column_id, values in (kept | fresh).items()}


def _passes(row: RowView, filters: Filters) -> bool:
    """Return whether the row passes every Show toggle.

    With the Pinned & starred group switch (``show_favourites``) on, pinned and
    starred rows pass every Show toggle; off, they are checked like any row.
    A row without a known category is never hidden; status 01 (the
    ``default`` status) and a row with attention red or higher are not affected
    by Show unassigned.
    """
    if is_favourite(row) and filters.show_favourites:
        return True
    if row.category is None:
        return True
    if row.category in ("bot_pickup", "bot_busy") and not filters.show_bot:
        return False
    if row.category == "human_action" and not filters.show_human:
        return False
    past_01 = row.status is not None and not row.status.default
    hidden = (
        past_01
        and row.assignment == "none"
        and not filters.show_unassigned
        and row.attention < Attention.RED
    )
    return not hidden


def count_hidden_by_show(rows: Iterable[RowView], filters: Filters) -> int:
    """Return how many rows fail a Show button; column filters are not considered."""
    return sum(1 for row in rows if not _passes(row, filters))


def apply_show(rows: Iterable[RowView], filters: Filters) -> tuple[RowView, ...]:
    """Drop the rows failing a Show toggle; column filters are not considered.

    Returns:
        The passing rows in the same order.
    """
    return tuple(row for row in rows if _passes(row, filters))


def apply_column_filters(
    rows: Sequence[RowView],
    *,
    column_filters: Mapping[str, Sequence[str]] | None = None,
    columns: Mapping[str, ValueFn] | None = None,
) -> tuple[RowView, ...]:
    """Drop the rows failing a column filter; Show toggles are not considered.

    The column filters have no favourites exemption; entries for columns
    missing from ``columns`` and empty entries are skipped.

    Returns:
        The passing rows in the same order.
    """
    known = columns or {}
    active = {
        column_id: frozenset(excluded)
        for column_id, excluded in (column_filters or {}).items()
        if excluded and column_id in known
    }
    if not active:
        return tuple(rows)
    return tuple(row for row in rows if row_passes(row, active, known))


def apply_filters(
    rows: Sequence[RowView],
    filters: Filters,
    *,
    column_filters: Mapping[str, Sequence[str]] | None = None,
    columns: Mapping[str, ValueFn] | None = None,
) -> tuple[RowView, ...]:
    """Drop the rows failing a Show toggle or a column filter.

    Same result as ``apply_column_filters`` over ``apply_show``.

    Returns:
        The passing rows in the same order.
    """
    return apply_column_filters(
        apply_show(rows, filters), column_filters=column_filters, columns=columns
    )
