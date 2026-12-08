"""Tests for the checkbox-task parser ``count_tasks``."""

from __future__ import annotations

import pytest

from mcp_coder.hub.core.tasks import TaskCount, count_tasks

FENCE = "```"


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        pytest.param(
            "- [ ] a\n- [x] b\n- [ ] c",
            TaskCount(2, 3, ("a", "c")),
            id="dash-bullets",
        ),
        pytest.param("* [ ] a\n* [x] b", TaskCount(1, 2, ("a",)), id="star-bullets"),
        pytest.param("+ [ ] a\n+ [x] b", TaskCount(1, 2, ("a",)), id="plus-bullets"),
        pytest.param("1. [ ] a\n2. [x] b", TaskCount(1, 2, ("a",)), id="ordered-dot"),
        pytest.param("1) [ ] a\n2) [x] b", TaskCount(1, 2, ("a",)), id="ordered-paren"),
        pytest.param(
            "- [ ] a\n  - [x] b\n    - [ ] c",
            TaskCount(2, 3, ("a", "c")),
            id="three-level-nesting",
        ),
        pytest.param(
            "10. Item\n    - [ ] a\n    - [x] b",
            TaskCount(1, 2, ("a",)),
            id="nested-under-ten",
        ),
        pytest.param(
            "> - [ ] x\n> > - [x] y",
            TaskCount(1, 2, ("x",)),
            id="blockquotes",
        ),
        pytest.param("- [X] a\n- [ ] b", TaskCount(1, 2, ("b",)), id="upper-x-done"),
        pytest.param(
            f"{FENCE}\n- [ ] a\n{FENCE}\n- [ ] b",
            TaskCount(1, 1, ("b",)),
            id="backtick-fence-skipped",
        ),
        pytest.param(
            "~~~\n- [ ] a\n~~~\n- [ ] b",
            TaskCount(1, 1, ("b",)),
            id="tilde-fence-skipped",
        ),
        pytest.param(
            f"{FENCE}python\n- [ ] a\n`````\n- [ ] b",
            TaskCount(1, 1, ("b",)),
            id="longer-closing-fence",
        ),
        pytest.param(
            f"{FENCE}\n~~~\n- [ ] a\n{FENCE}\n- [ ] b",
            TaskCount(1, 1, ("b",)),
            id="tilde-inside-backtick-fence",
        ),
        pytest.param(
            f"- [ ] a\n{FENCE}\n- [ ] b\n- [x] c",
            TaskCount(1, 1, ("a",)),
            id="unclosed-fence-to-end",
        ),
        pytest.param(
            f"- {FENCE}bash\n  echo\n  {FENCE}\n- [ ] a\n- [ ] b\n",
            TaskCount(2, 2, ("a", "b")),
            id="fence-on-bullet-item",
        ),
        pytest.param(
            f"1. {FENCE}sh\n   - [ ] x\n   {FENCE}\n2. [ ] a",
            TaskCount(1, 1, ("a",)),
            id="fence-on-ordered-item",
        ),
        pytest.param(
            f"{FENCE}x{FENCE}\n- [ ] a",
            TaskCount(1, 1, ("a",)),
            id="inline-code-not-a-fence",
        ),
        pytest.param(
            "<!-- - [ ] a -->\n- [ ] b",
            TaskCount(1, 1, ("b",)),
            id="single-line-comment",
        ),
        pytest.param(
            "<!--\n- [ ] a\n- [x] b\n-->\n- [ ] c",
            TaskCount(1, 1, ("c",)),
            id="multi-line-comment",
        ),
        pytest.param(
            "- [ ] a\n<!--\n- [ ] b\n- [ ] c",
            TaskCount(1, 1, ("a",)),
            id="unclosed-comment-at-line-start",
        ),
        pytest.param(
            "- [ ] a <!-- note -->",
            TaskCount(1, 1, ("a",)),
            id="trailing-comment",
        ),
        pytest.param(
            "- [ ] handle `<!--`\n- [ ] b",
            TaskCount(2, 2, ("handle `<!--`", "b")),
            id="mid-line-unclosed-comment",
        ),
        pytest.param(
            f"- [ ] a\n{FENCE}html\n<!-- template start\n{FENCE}\n- [ ] b\n- [ ] c\n",
            TaskCount(3, 3, ("a", "b", "c")),
            id="comment-inside-fence-is-literal",
        ),
        pytest.param(
            "- [ ] strip `<!--` markers\n- [ ] b\n"
            "- [ ] keep `<!--` and `-->` literal\n- [ ] map `-->` arrows\n",
            TaskCount(
                4,
                4,
                (
                    "strip `<!--` markers",
                    "b",
                    "keep `<!--` and `-->` literal",
                    "map `-->` arrows",
                ),
            ),
            id="comment-markers-in-code-spans",
        ),
        pytest.param(
            "- [ ] a <!-- note\n  more -->\n- [ ] b",
            TaskCount(2, 2, ("a", "b")),
            id="inline-comment-over-continuation-line",
        ),
        pytest.param(
            "Text <!-- open\n\n- [ ] a\n\n-->",
            TaskCount(1, 1, ("a",)),
            id="inline-comment-stops-at-blank-line",
        ),
        pytest.param(
            "    - [ ] x",
            TaskCount(1, 1, ("x",)),
            id="four-space-indent",
        ),
        pytest.param(
            "- [ ] a\r\n- [x] b\r\n- [ ] c\r\n",
            TaskCount(2, 3, ("a", "c")),
            id="crlf",
        ),
        pytest.param("[ ] x\n- [x] y", TaskCount(0, 1, ()), id="bare-checkbox"),
        pytest.param("- [~] x\n- [x] y", TaskCount(0, 1, ()), id="tilde-checkbox"),
        pytest.param(
            "- [ ]   spaced  ",
            TaskCount(1, 1, ("spaced",)),
            id="open-item-stripped",
        ),
        pytest.param(
            "- [x] a\n- [x] b",
            TaskCount(0, 2, ()),
            id="all-done",
        ),
        pytest.param("# Title\n\n- item\n- other", None, id="no-checkboxes"),
        pytest.param("", None, id="empty-body"),
    ],
)
def test_count_tasks(body: str, expected: TaskCount | None) -> None:
    """``count_tasks`` counts checkbox tasks as GitHub renders them."""
    assert count_tasks(body) == expected


def test_shim_reexports_checkbox_pattern() -> None:
    """The task-tracker shim re-exports ``CHECKBOX_PATTERN``."""
    from mcp_coder.workflow_utils.task_tracker import CHECKBOX_PATTERN

    assert CHECKBOX_PATTERN.match("- [ ] a") is not None
