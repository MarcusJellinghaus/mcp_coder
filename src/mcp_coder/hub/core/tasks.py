"""Pure checkbox-task counting for an issue body."""

from __future__ import annotations

import re
from dataclasses import dataclass

from mcp_coder.workflow_utils.task_tracker import CHECKBOX_PATTERN, is_task_line

_COMMENT = re.compile(r"<!--.*?-->|^[ \t>]*<!--(?!.*?-->).*", re.DOTALL | re.MULTILINE)
"""A closed HTML comment, or an unclosed one starting a line (runs to the end)."""

_FENCE = re.compile(r"(`{3,}|~{3,})")
"""Opening or closing line of a fenced code block."""

_MARKER = re.compile(r"(?:[-*+]|\d{1,9}[.)])\s+")
"""Bullet or ordered list marker, including the whitespace after it."""


@dataclass(frozen=True)
class TaskCount:
    """Checkbox tasks of one issue body; ``open_items`` in body order."""

    open: int
    total: int
    open_items: tuple[str, ...]


def count_tasks(body: str) -> TaskCount | None:
    """Count the checkbox tasks as GitHub renders them; ``None`` without any.

    A task is a list item (``-``, ``*``, ``+``, ``1.`` or ``1)``) whose text
    ``is_task_line`` accepts, outside fenced code blocks (backtick or tilde;
    an unclosed fence runs to the end) and outside HTML comments.

    Accepted edge cases:

    - Indented ``- [ ]`` counts: indented code blocks are not skipped.
    - Comments are removed before fences are tracked, so a ``<!--`` inside a
      code fence acts as a comment: a closed one is removed; an unclosed one
      at a line start drops the rest of the body.
    - A mid-line ``<!--`` closed by a later ``-->`` removes the text between,
      also across lines and inside inline code. A mid-line ``<!--`` without
      ``-->`` stays as text.
    - ``is_task_line`` is reused as is, so e.g. ``- [ ]`` without text counts.

    Returns:
        The open and total counts with the stripped text of every open task,
        or ``None`` when the body holds no task.
    """
    fence: str | None = None
    total = 0
    open_items: list[str] = []
    for line in _COMMENT.sub("", body).splitlines():
        text = line.lstrip(" \t>")
        marker = _MARKER.match(text)
        item = text[marker.end() :] if marker else text
        # A fence may open right after a list marker (``- ```bash``).
        fence_text = text if fence is not None else item
        fence_match = _FENCE.match(fence_text)
        if (
            fence_match
            and fence is None
            and fence_match[1][0] == "`"
            and "`" in fence_text[fence_match.end() :]
        ):
            fence_match = None  # inline code, not a fence
        if fence_match:
            if fence is None:
                fence = fence_match[1]
            elif (
                fence_match[1][0] == fence[0]
                and len(fence_match[1]) >= len(fence)
                and not fence_text[fence_match.end() :].strip()
            ):
                fence = None
            continue
        if fence is not None or marker is None:
            continue
        rest = item.strip()
        is_task, done = is_task_line(rest)
        checkbox = CHECKBOX_PATTERN.match(rest)
        if not is_task or checkbox is None:
            continue
        total += 1
        if not done:
            open_items.append(rest[checkbox.end() :].strip())
    if not total:
        return None
    return TaskCount(len(open_items), total, tuple(open_items))
