"""Diagnostics export of the hub: JSON-safe conversion, redaction, row details.

Qt-free. Imported only from ``hub/ui``: nothing in ``hub/core`` may import
this module, because ``columns/basic.py`` imports ``publish`` and an import
from core would close a cycle through it.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import fields, is_dataclass
from datetime import date, datetime
from enum import Enum
from typing import Any, TypeGuard

from mcp_coder.utils.log_utils import REDACTED_VALUE, SENSITIVE_KEY_PATTERNS

from .assess.pr_cell import PR_CELL
from .model import IssueKey, PartKey, RowView

__all__ = [
    "MAX_ITEMS",
    "MAX_TEXT",
    "clean",
    "key_text",
    "row_details_text",
    "scrub_text",
    "to_jsonable",
]

MAX_TEXT = 2000
"""Characters kept per string by ``clean``."""
MAX_ITEMS = 1000
"""Items kept per list by ``clean``."""

_KEYS = "|".join(re.escape(p) for p in sorted(SENSITIVE_KEY_PATTERNS))
_TOKEN_RE = re.compile(
    r"\b(?:gh[opsu]_[A-Za-z0-9]{16,}|github_pat_[A-Za-z0-9_]{16,})"
    r"|\b(?i:bearer)\s+[A-Za-z0-9._~+/=-]+"
)
"""GitHub tokens and ``Bearer <credential>``."""
_PAIR_RE = re.compile(
    rf"\b([\w.-]*(?:{_KEYS})[\w.-]*)([\"']?\s*[=:]\s*)(\"[^\"]*\"|'[^']*'|[^\s,;&\"']+)",
    re.IGNORECASE,
)
"""``key=value`` / ``key: value`` whose key contains a sensitive pattern."""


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


def to_jsonable(obj: object) -> Any:
    """Return ``obj`` as dicts, lists, strings, numbers, booleans and ``None``.

    Enums become their name, NamedTuples and dataclasses dicts of their
    fields, datetimes ISO text, sets sorted lists. A nested ``RowView``
    becomes its key text so group trees stay small. Anything else becomes
    ``str(obj)``, so ``json.dumps`` of the result always succeeds.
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
        return to_jsonable(obj._asdict())
    if is_dataclass(obj) and not isinstance(obj, type):
        return {f.name: to_jsonable(getattr(obj, f.name)) for f in fields(obj)}
    if isinstance(obj, Mapping):
        return {_key(k): to_jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (set, frozenset)):
        return [to_jsonable(v) for v in sorted(obj, key=str)]
    if isinstance(obj, (list, tuple)):
        return [to_jsonable(v) for v in obj]
    return str(obj)


def scrub_text(text: str) -> str:
    """Return ``text`` with tokens and sensitive ``key=value`` values redacted.

    Tokens go first: a pair value stops at whitespace, so ``token=Bearer x``
    needs the token rule. Bare hex is kept, so commit SHAs survive.
    """
    text = _TOKEN_RE.sub(REDACTED_VALUE, text)
    return _PAIR_RE.sub(lambda m: m[1] + m[2] + REDACTED_VALUE, text)


def _sensitive(key: str) -> bool:
    lowered = key.lower()
    return any(pattern in lowered for pattern in SENSITIVE_KEY_PATTERNS)


def clean(obj: Any) -> Any:
    """Return the ``to_jsonable`` output ``obj`` redacted and size-capped.

    Values under a sensitive key become ``REDACTED_VALUE``; every string is
    scrubbed and cut at ``MAX_TEXT`` characters; lists keep ``MAX_ITEMS``
    items followed by a ``"…and K more"`` marker.
    """
    if isinstance(obj, dict):
        return {
            k: REDACTED_VALUE if _sensitive(k) else clean(v) for k, v in obj.items()
        }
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


def row_details_text(row: RowView) -> str:
    """Return the row's details: attention, why-lines, selectors, PR flags, holds.

    Sections without entries are left out, except attention and selectors.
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
    return "\n".join(lines)
