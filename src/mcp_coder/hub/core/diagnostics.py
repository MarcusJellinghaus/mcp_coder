"""Diagnostics export of the hub: JSON-safe conversion, redaction, row details.

``build_diagnostics`` renders the last snapshot, settings-derived modes, the
About text, a stall summary and the log tail as one fenced JSON block from
redacted, size-capped data.

Qt-free. Imported only from ``hub/ui``: nothing in ``hub/core`` may import
this module, because ``columns/basic.py`` imports ``publish`` and an import
from core would close a cycle through it.
"""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Iterable, Mapping, Sequence, Sized
from dataclasses import fields, is_dataclass
from datetime import date, datetime
from enum import Enum
from typing import TYPE_CHECKING, Any, TypeGuard

from mcp_coder.utils.log_utils import REDACTED_VALUE, SENSITIVE_KEY_PATTERNS

from .actions.open_console import console_url
from .assess.jenkins_cell import JENKINS_CELL
from .assess.pr_cell import PR_CELL
from .assess.work_order import WORK_ORDER
from .filters import (
    Filters,
    _passes,
    count_hidden_by_show,
    filterable_columns,
    row_passes,
)
from .log_buffer import LogLine
from .model import Attention, HubSnapshot, IssueKey, PartKey, RowView
from .redaction import scrub_text
from .settings import Settings
from .sources.issue_cache import LaunchPreview
from .sources.open_prs import OpenPrs
from .sources.pr_health import unlinked_mode
from .stall_text import STALL_LOGGER, stall_ms

if TYPE_CHECKING:
    from .columns.base import ColumnSpec

__all__ = [
    "LOG_TAIL_LINES",
    "MAX_ITEMS",
    "MAX_ROWS",
    "MAX_TEXT",
    "NO_LOG_MATCHES_TEXT",
    "NO_LOG_TEXT",
    "NO_SNAPSHOT_TEXT",
    "VALUE_FACTS",
    "build_diagnostics",
    "clean",
    "key_text",
    "row_details_text",
    "to_jsonable",
]

MAX_TEXT = 2000
"""Characters kept per string by ``clean``."""
MAX_ITEMS = 1000
"""Items kept per list by ``clean``."""
MAX_ROWS = 500
"""Rows listed by ``build_diagnostics``; the rest are counted."""
LOG_TAIL_LINES = 200
"""Most recent log lines exported."""
NO_SNAPSHOT_TEXT = "no snapshot yet"
"""Diagnostics text while the window has no snapshot."""
NO_LOG_TEXT = "log buffer unavailable"
"""``log_tail`` section when there is no log buffer."""
NO_LOG_MATCHES_TEXT = "no error, warning or decision lines"
"""Jenkins log section of the row details when the excerpt has no matches."""
VALUE_FACTS = frozenset(
    {
        "executors",
        "rate_limit",
        "cpu",
        "bot_summary",
        "launch_capacity",
        "sessions_summary",
        "me",
    }
)
"""Global facts exported with their value; others get a count at most.

Values such as ``launch_preview`` and ``status_rows`` carry issue bodies and
local paths, so they stay out.
"""

_REPEATED_CELLS = frozenset(
    {
        "status",  # the entry's ``status``
        "repo",  # the repo part of ``key``
        "issue",  # the number part of ``key``
        "work_order",  # the entry's ``work_order``
    }
)
"""Column ids whose text a row entry already holds in another field."""


def key_text(key: IssueKey) -> str:
    """Return ``owner/repo#N``."""
    return f"{key[0]}#{key[1]}"


def _is_issue_key(obj: object) -> TypeGuard[IssueKey]:
    return (
        isinstance(obj, tuple)
        and len(obj) == 2
        and isinstance(obj[0], str)
        and isinstance(obj[1], int)
        and not isinstance(obj[1], bool)
    )


def _key(key: object) -> str:
    """Return the JSON object key of a mapping key."""
    if _is_issue_key(key):
        return key_text(key)
    if isinstance(key, PartKey):
        return key.name
    return str(key)


def _sensitive(name: str) -> bool:
    lowered = name.lower()
    return any(pattern in lowered for pattern in SENSITIVE_KEY_PATTERNS)


def _record(items: Iterable[tuple[str, object]]) -> dict[str, Any]:
    """Return field name → converted value; sensitive field names are redacted."""
    return {
        name: REDACTED_VALUE if _sensitive(name) else to_jsonable(value)
        for name, value in items
    }


def to_jsonable(obj: object) -> Any:
    """Return ``obj`` as dicts, lists, strings, numbers, booleans and ``None``.

    Enums become their name, NamedTuples and dataclasses dicts of their
    fields, datetimes ISO text, sets sorted lists. A nested ``RowView``
    becomes its key text so group trees stay small. Issue keys become
    ``owner/repo#N``, in values as in mapping keys, so group-tree keys,
    ``components`` and ``headers`` share one spelling. Anything else becomes
    ``str(obj)``, so ``json.dumps`` of the result always succeeds.

    A NamedTuple or dataclass field whose name contains a
    ``SENSITIVE_KEY_PATTERNS`` entry (case-insensitive) becomes
    ``REDACTED_VALUE``. Mapping keys are data (repo, source, part, column
    names, issue keys), so a repo named ``credential_helper`` keeps its state.
    """
    if obj is None or isinstance(obj, (bool, str)):
        return obj
    if isinstance(obj, Enum):
        return obj.name
    if isinstance(obj, (int, float)):
        return obj
    if isinstance(obj, (datetime, date)):
        return obj.isoformat()
    if isinstance(obj, RowView):
        return key_text(obj.key)
    if isinstance(obj, tuple) and hasattr(obj, "_asdict"):
        return _record(obj._asdict().items())
    if is_dataclass(obj) and not isinstance(obj, type):
        return _record((f.name, getattr(obj, f.name)) for f in fields(obj))
    if isinstance(obj, Mapping):
        return {_key(k): to_jsonable(v) for k, v in obj.items()}
    if _is_issue_key(obj):
        return key_text(obj)
    if isinstance(obj, (set, frozenset)):
        return [to_jsonable(v) for v in sorted(obj, key=str)]
    if isinstance(obj, (list, tuple)):
        return [to_jsonable(v) for v in obj]
    return str(obj)


def clean(obj: Any) -> Any:
    """Return the ``to_jsonable`` output ``obj`` scrubbed and size-capped.

    Every string is scrubbed and cut at ``MAX_TEXT`` characters; lists keep
    ``MAX_ITEMS`` items followed by a ``"…and K more"`` marker. Keys are left
    alone: ``to_jsonable`` already redacted sensitive field names.
    """
    if isinstance(obj, dict):
        return {k: clean(v) for k, v in obj.items()}
    if isinstance(obj, list):
        items = [clean(v) for v in obj[:MAX_ITEMS]]
        if len(obj) > MAX_ITEMS:
            items.append(f"…and {len(obj) - MAX_ITEMS} more")
        return items
    if isinstance(obj, str):
        text = scrub_text(obj)
        if len(text) > MAX_TEXT:
            return text[:MAX_TEXT] + f"…(+{len(text) - MAX_TEXT} chars)"
        return text
    return obj


def _jenkins_log_lines(row: RowView) -> list[str]:
    """Return the Jenkins log section; empty without an excerpt.

    The excerpt text was scrubbed when the source stored it, so it is shown
    as is, timestamps included.
    """
    cell = row.cells.get(JENKINS_CELL)
    if cell is None or cell.excerpt is None:
        return []
    matches = cell.excerpt.matches
    lines = [f"Jenkins log (#{cell.number}, {cell.status}):"]
    lines += [f"{match.line_number:>6}: {match.text}" for match in matches] or [
        f"  {NO_LOG_MATCHES_TEXT}"
    ]
    if cell.excerpt.total > len(matches):
        lines.append(f"  … {cell.excerpt.total - len(matches)} more")
    url = console_url(row)
    if url is not None:
        lines.append(f"  {url}")
    return lines


def row_details_text(row: RowView) -> str:
    """Return the row's details: attention, why-lines, selectors, PR flags, holds.

    A running build whose log is quiet adds its log tail, each line scrubbed.
    The Jenkins log section (matched lines of a failed, unstable or aborted
    build, then its console URL) comes last. Sections without entries are
    left out, except attention and selectors.
    """
    lines = [f"Attention: {row.attention.name}"]
    lines += [f"  {reason}" for reason in row.attention_reasons]
    if row.why:
        lines.append("Why:")
        lines += [f"  {line}" for line in row.why]
    lines.append(f"Listed because: {', '.join(row.selected_by)}")
    cell = row.cells.get(PR_CELL)
    if cell is not None and cell.flags:
        lines.append("PR flags:")
        lines += [f"  {flag.text}: {flag.source}" for flag in cell.flags]
    if row.hold_reasons:
        lines.append("Held:")
        lines += [f"  {reason.text}" for reason in row.hold_reasons]
    jenkins = row.cells.get(JENKINS_CELL)
    tail = jenkins.log_tail if jenkins is not None else None
    if tail is not None and tail.quiet_since is not None:
        since = tail.quiet_since.astimezone()
        lines.append(
            f"Jenkins log tail (#{tail.number}, no log output since {since:%H:%M}):"
        )
        lines += [f"  {scrub_text(line)}" for line in tail.lines]
    lines += _jenkins_log_lines(row)
    return "\n".join(lines)


def build_diagnostics(
    snapshot: HubSnapshot,
    about_text: str,
    log_tail: Sequence[LogLine] | None,
    settings: Settings,
    columns: Sequence[ColumnSpec],
) -> str:
    """Return the diagnostics text: a header line and one fenced JSON block.

    The data passes ``to_jsonable`` and ``clean``, so it carries no secret
    and no unbounded list.

    Returns:
        ``# mcp-coder hub diagnostics``, then the cleaned data as one fenced
        ``json`` block.
    """
    data: dict[str, object] = {
        "about": about_text,
        "overview": {
            "taken_at": snapshot.taken_at,
            "view_mode": snapshot.view_mode.id,
            "pr_mode": unlinked_mode(settings),
            "show": Filters.from_settings(settings),
            "paused_until": snapshot.paused_until,
            "config_error": snapshot.config_error,
            "settings_problem": snapshot.settings_problem,
        },
        "sources": snapshot.sources,
        "cycles": snapshot.cycles,
        "repos": snapshot.repos,
        "global_facts": _global_facts(snapshot),
        "hidden_rows": _hidden_rows(snapshot, settings, columns),
        "rows": _rows(snapshot),
        "links": _links(snapshot),
        "footer": snapshot.footer,
        "stalls": _stalls(log_tail),
        "log_tail": _log_tail(log_tail),
    }
    safe = clean(to_jsonable(data))
    return "\n".join(
        [
            "# mcp-coder hub diagnostics",
            "",
            "```json",
            json.dumps(safe, indent=1, ensure_ascii=False),
            "```",
            "",
        ]
    )


def _global_facts(snapshot: HubSnapshot) -> dict[str, dict[str, object]]:
    """Return each global fact's time and error, plus its value or item count.

    Only ``VALUE_FACTS`` keep their value; the others get a ``count`` when
    the value is sized.
    """
    result: dict[str, dict[str, object]] = {}
    for part, fact in sorted(snapshot.global_facts.items(), key=lambda i: i[0].name):
        entry: dict[str, object] = {"fetched_at": fact.fetched_at, "error": fact.error}
        value = fact.value
        if part.name in VALUE_FACTS:
            entry["value"] = value
        elif isinstance(value, OpenPrs):
            entry["count"] = len(value.rows)
        elif isinstance(value, LaunchPreview):
            entry["count"] = len(value.eligible)
        elif isinstance(value, Sized) and not isinstance(value, str):
            entry["count"] = len(value)
        result[part.name] = entry
    return result


def _hidden_rows(
    snapshot: HubSnapshot, settings: Settings, columns: Sequence[ColumnSpec]
) -> dict[str, int]:
    """Count the scope rows hidden by Show toggles and by column filters.

    A row failing both counts under ``show`` only.

    Returns:
        ``scope_rows`` and ``rows`` totals and the ``show`` and
        ``column_filters`` hidden counts.
    """
    filters = Filters.from_settings(settings)
    lookups = filterable_columns(columns)
    active = {cid: frozenset(ex) for cid, ex in snapshot.column_filters.items()}
    show = count_hidden_by_show(snapshot.scope_rows, filters)
    by_column = sum(
        1
        for row in snapshot.scope_rows
        if _passes(row, filters) and not row_passes(row, active, lookups)
    )
    return {
        "scope_rows": len(snapshot.scope_rows),
        "rows": len(snapshot.rows),
        "show": show,
        "column_filters": by_column,
    }


def _rows(snapshot: HubSnapshot) -> list[object]:
    """Return up to ``MAX_ROWS`` row entries, attention yellow or higher first."""
    ordered = [r for r in snapshot.rows if r.attention >= Attention.YELLOW]
    ordered += [r for r in snapshot.rows if r.attention < Attention.YELLOW]
    entries: list[object] = [_row_entry(row) for row in ordered[:MAX_ROWS]]
    if len(ordered) > MAX_ROWS:
        entries.append(f"…and {len(ordered) - MAX_ROWS} more rows")
    return entries


def _empty(value: object) -> bool:
    """Whether a row-entry value is left out.

    Returns:
        True for ``None``, ``""`` and an empty container; ``0`` and ``False``
        are values and give False.
    """
    return value is None or (isinstance(value, Sized) and len(value) == 0)


def _row_entry(row: RowView) -> dict[str, object]:
    """Return one row's identity, state, reasons, cell texts and PR cell.

    Cells repeating another field (``_REPEATED_CELLS``) and empty values are
    left out.
    """
    work_order = row.cells.get(WORK_ORDER)
    pr = row.cells.get(PR_CELL)
    entry: dict[str, object] = {
        "key": key_text(row.key),
        "kind": row.kind,
        "status": row.status.name if row.status is not None else None,
        "category": row.category,
        "assignment": row.assignment,
        "attention": row.attention,
        "attention_reasons": row.attention_reasons,
        "why": row.why,
        "selected_by": row.selected_by,
        "hold_reasons": [reason.text for reason in row.hold_reasons],
        "work_order": work_order.order if work_order is not None else None,
        "stale": row.stale,
        "cells": {
            cid: render.text
            for cid, render in row.render.items()
            if cid not in _REPEATED_CELLS and render.text
        },
        "pr": pr,
    }
    return {name: value for name, value in entry.items() if not _empty(value)}


def _links(snapshot: HubSnapshot) -> dict[str, object]:
    """Return link counts, open blockers, epic progress, groups and member links.

    ``components`` maps each work group to its members, ``headers`` each
    group to its header issue. ``members`` covers every member of each work
    group that holds a shown row: ``is_parent`` plus the raw ``parent``,
    ``sub_issues`` and ``blocked_by`` fields (``None`` = not fetched), so
    both edge sides are exported (a parent's ``sub_issues``, a child's
    ``parent``). Fields are read one at a time, never the whole issue, which
    carries the body.
    """
    links = snapshot.links
    members_of: dict[IssueKey, list[IssueKey]] = {}
    for key, group in links.components.items():
        members_of.setdefault(group, []).append(key)
    shown = {
        links.components[r.key] for r in snapshot.rows if r.key in links.components
    }
    members = {
        key: {
            "is_parent": key in links.is_parent,
            "parent": issue.get("parent"),
            "sub_issues": issue.get("sub_issues"),
            "blocked_by": issue.get("blocked_by"),
        }
        for group in sorted(shown)
        for key in members_of[group]
        if (issue := snapshot.issues.get(key)) is not None
    }
    return {
        "counts": {
            "blocking": len(links.blocking),
            "epics": len(links.epics),
            "open_blockers": len(links.open_blockers),
        },
        "open_blockers": [
            f"{key_text(key)} ← {', '.join(map(key_text, blockers))}"
            for key, blockers in links.open_blockers.items()
        ],
        "epic_progress": [
            f"{key_text(key)}: {done}/{total}"
            for key, (done, total) in links.progress.items()
        ],
        "components": members_of,
        "headers": links.headers,
        "members": members,
        "groups": snapshot.groups,
    }


def _log_tail(lines: Sequence[LogLine] | None) -> list[str] | str:
    """Return the last ``LOG_TAIL_LINES`` log lines as text, or ``NO_LOG_TEXT``."""
    if lines is None:
        return NO_LOG_TEXT
    result = []
    for line in lines[-LOG_TAIL_LINES:]:
        stamp = time.strftime("%H:%M:%S", time.localtime(line.time))
        text = (
            f"{stamp} {logging.getLevelName(line.level)} {line.logger}: {line.message}"
        )
        if line.exc_text:
            text += "\n" + line.exc_text
        result.append(text)
    return result


def _stalls(lines: Sequence[LogLine] | None) -> dict[str, int | None] | str:
    """Return count and longest duration of the stall records in the exported tail.

    Returns:
        ``{"count": N, "max_ms": M}`` (``max_ms`` ``None`` without records),
        or ``NO_LOG_TEXT`` when there is no log buffer.
    """
    if lines is None:
        return NO_LOG_TEXT
    durations = [
        ms
        for line in lines[-LOG_TAIL_LINES:]
        if line.logger == STALL_LOGGER and (ms := stall_ms(line.message)) is not None
    ]
    return {"count": len(durations), "max_ms": max(durations, default=None)}
