"""Pure checkbox-task counting for an issue body."""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass

from mcp_coder.workflow_utils.task_tracker import CHECKBOX_PATTERN, is_task_line

_FENCE = re.compile(r"(`{3,}|~{3,})")
"""Opening or closing line of a fenced code block."""

_MARKER = re.compile(r"(?:[-*+]|\d{1,9}[.)])\s+")
"""Bullet or ordered list marker, including the whitespace after it."""

_CODE_OR_COMMENT = re.compile(r"(?<!`)(`+)(?!`).+?(?<!`)\1(?!`)|<!--.*?-->", re.DOTALL)
"""An inline code span (group 1 set) or an inline HTML comment."""


@dataclass(frozen=True)
class TaskCount:
    """Checkbox tasks of one issue body; ``open_items`` in body order."""

    open: int
    total: int
    open_items: tuple[str, ...]


def _opens_fence(item: str) -> str | None:
    """Return the fence opened by ``item`` (text after any list marker)."""
    match = _FENCE.match(item)
    if match is None:
        return None
    if match[1][0] == "`" and "`" in item[match.end() :]:
        return None  # inline code, not a fence
    return match[1]


def _closes_fence(fence: str, text: str) -> bool:
    """Return whether ``text`` closes ``fence``: same character, at least as long."""
    match = _FENCE.match(text)
    return (
        match is not None
        and match[1][0] == fence[0]
        and len(match[1]) >= len(fence)
        and not text[match.end() :].strip()
    )


def _blocks(body: str) -> Iterator[list[str]]:
    """Yield the paragraph-like line groups outside fences and HTML comment blocks.

    A group starts at a list-marker line or after a blank line and runs over
    its continuation lines; fences and comment blocks end it. A comment block
    is a line starting with ``<!--`` and runs to the line holding ``-->``.
    """
    block: list[str] = []
    fence: str | None = None
    in_comment = False
    for line in body.splitlines():
        if in_comment:
            in_comment = "-->" not in line
            continue
        text = line.lstrip(" \t>")
        if fence is not None:
            if _closes_fence(fence, text):
                fence = None
            continue
        marker = _MARKER.match(text)
        item = text[marker.end() :] if marker else text
        # A fence or comment block may open right after a list marker.
        fence = _opens_fence(item)
        starts_comment = item.startswith("<!--")
        if fence is not None or starts_comment or marker or not text.strip():
            if block:
                yield block
            block = []
        if starts_comment:
            in_comment = "-->" not in item[4:]
        elif fence is None and text.strip():
            block.append(line)
    if block:
        yield block


def _drop_comments(text: str) -> str:
    """Return ``text`` without inline HTML comments; code spans stay as is."""
    return _CODE_OR_COMMENT.sub(
        lambda match: match[0] if match[1] is not None else "", text
    )


def count_tasks(body: str) -> TaskCount | None:
    """Count the checkbox tasks as GitHub renders them; ``None`` without any.

    A task is a list item (``-``, ``*``, ``+``, ``1.`` or ``1)``) whose text
    ``is_task_line`` accepts, outside fenced code blocks (backtick or tilde;
    an unclosed fence runs to the end) and outside HTML comments. A comment
    starting a line hides every line up to the one holding ``-->`` (to the
    end when unclosed). An inline comment is removed from the task text; it
    never spans a blank line or another list item, and ``<!--`` / ``-->``
    inside a code span or a fenced block stay literal text.

    Accepted edge cases:

    - Indented ``- [ ]`` counts: indented code blocks are not skipped.
    - ``is_task_line`` is reused as is, so e.g. ``- [ ]`` without text counts.

    Returns:
        The open and total counts with the stripped text of every open task,
        or ``None`` when the body holds no task.
    """
    total = 0
    open_items: list[str] = []
    for block in _blocks(body):
        first = _drop_comments("\n".join(block)).split("\n", 1)[0]
        text = first.lstrip(" \t>")
        marker = _MARKER.match(text)
        if marker is None:
            continue
        rest = text[marker.end() :].strip()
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
