# Step 1 — Parser `count_tasks` / `TaskCount`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md`:
> write the table tests first, then the shim change and `hub/core/tasks.py`.
> Run pylint, pytest (fast unit tests, `-n auto`), mypy and lint-imports;
> format; one commit.

## WHERE

- Modify `src/mcp_coder/workflow_utils/task_tracker.py`
- Create `src/mcp_coder/hub/core/tasks.py`
- Create `tests/hub/core/test_tasks.py`

## WHAT

Shim: add `CHECKBOX_PATTERN` to the `from mcp_workspace.workflows.task_tracker
import (...)` list and to `__all__` (keep both lists sorted).

`hub/core/tasks.py` (pure, Qt-free, no new dependency):

```python
@dataclass(frozen=True)
class TaskCount:
    """Checkbox tasks of one issue body; ``open_items`` in body order."""
    open: int
    total: int
    open_items: tuple[str, ...]

def count_tasks(body: str) -> TaskCount | None:
    """Count the checkbox tasks as GitHub renders them; ``None`` without any."""
```

## HOW

- `from mcp_coder.workflow_utils.task_tracker import CHECKBOX_PATTERN, is_task_line`
  (never `mcp_workspace` directly: `mcp_workspace_isolation` contract).
- Module-level compiled regexes:
  - `_COMMENT = re.compile(r"<!--.*?-->|^[ \t>]*<!--(?!.*?-->).*", re.DOTALL | re.MULTILINE)`:
    a closed `<!--…-->` is always removed; an unclosed `<!--` is removed to
    the end of the body only when it starts a line (after indentation /
    `>`), as GitHub renders it. A mid-line or inline-code `<!--` with no
    closing `-->` stays as text, so later tasks still count.
  - `_FENCE = re.compile(r"(`{3,}|~{3,})")`: a backtick line opens a fence
    only when the rest of the line has no backtick (CommonMark: a backtick
    fence's info string cannot contain one, so a line of three backticks,
    `x`, three backticks is inline code, not a fence).
  - `_MARKER = re.compile(r"(?:[-*+]|\d{1,9}[.)])\s+")`
- Docstring lists the accepted edge cases: indented `- [ ]` counts (indented
  code is not skipped); comments are removed before fences are tracked, so a
  `<!--` inside a code fence acts as a comment (closed: the comment is
  removed; unclosed at a line start: the rest of the body is dropped); a
  mid-line `<!--` closed by a later `-->` removes the text between, also
  across lines and inline code; `is_task_line` is reused as is, so e.g.
  `- [ ]` without text counts.

## ALGORITHM

```
fence = None; total = 0; open_items = []
for line in _COMMENT.sub("", body).splitlines():
    text = line.lstrip(" \t>")                      # indentation + blockquotes
    m = _FENCE.match(text)
    if m and fence is None and m[1][0] == "`" and "`" in text[m.end():]:
        m = None                                    # inline code, not a fence
    if m:                                           # open / close / skip fence lines
        if fence is None: fence = m[1]
        elif m[1][0] == fence[0] and len(m[1]) >= len(fence) and not text[m.end():].strip(): fence = None
        continue
    if fence is not None or not (marker := _MARKER.match(text)): continue
    rest = text[marker.end():].strip(); is_task, done = is_task_line(rest)
    match = CHECKBOX_PATTERN.match(rest)
    if not is_task or match is None: continue
    total += 1; if not done: open_items.append(rest[match.end():].strip())
return TaskCount(len(open_items), total, tuple(open_items)) if total else None
```

## DATA

`TaskCount(open=2, total=3, open_items=("a", "c"))` for
`"- [ ] a\n- [x] b\n- [ ] c"`; `None` for a body without a task or `""`.

## Tests (`tests/hub/core/test_tasks.py`, write first)

One `pytest.mark.parametrize` table `(body, expected)` with readable ids,
`expected` a `TaskCount` or `None`. Cases:

- `-`, `*`, `+` bullets; ordered `1.` and `1)`
- 3-level nesting; tasks nested under a `10.` item
- blockquote `> - [ ] x` and `> > - [x] y`
- upper-case `X` counts as done
- ``` fence and ~~~ fence skipped; closing fence longer than the opening;
  a ~~~ line inside a ``` fence does not close it; unclosed fence skips to the end;
  a line of three backticks, `x`, three backticks (inline code) followed by
  `- [ ] a` → total 1 (no fence opened)
- single-line and multi-line HTML comment skipped; an unclosed `<!--`
  starting a line skips to the end; `- [ ] a <!-- note -->` counts with text
  `a`; ``"- [ ] handle `<!--`\n- [ ] b"`` (mid-line,
  unclosed) → total 2, `open_items == ("handle `<!--`", "b")`
- 4-space indented `    - [ ] x` counts
- CRLF body
- bare `[ ] x` and `- [~] x` not counted
- body without checkboxes → `None`; empty body → `None`
- `open_items`: stripped text after the checkbox, in body order (e.g.
  `"- [ ]   spaced  "` → `"spaced"`)

Plus one test that the shim re-exports `CHECKBOX_PATTERN`
(`from mcp_coder.workflow_utils.task_tracker import CHECKBOX_PATTERN`).
