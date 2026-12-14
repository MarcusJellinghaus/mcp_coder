# Step 3 — Rendering comment rows and notes

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_3.md`).
> Steps 1–2 are done (`CommentEntry`, `row_sort_key`, `comments` fields,
> `comments_error`). Implement step 3 only, test first: write the tests below, then
> the code, then make all checks pass. One commit.

## WHERE

- `src/mcp_coder/services/issue_timeline/render.py`
- `tests/services/issue_timeline/test_render.py`
- `tests/hub/ui/test_history_dialog.py` (assertions on the notes only)

## WHAT

```python
TOOLTIP_LINES = 10
NO_COMMENTS_NOTE = "no comments (a failed request also shows as none — see the log)"

def comment_body(comment: CommentEntry) -> str: ...
def row_cells(row: TimelineRow, now: datetime, *, withhold: bool = False) -> Cells: ...
def notes(timeline: IssueTimeline) -> list[str]: ...          # extended
def table_rows(timeline: IssueTimeline) -> list[TableRow]: ...  # extended
def timeline_text(timeline: IssueTimeline) -> str: ...         # extended
```

Private helpers: `_first_line(text)`, `_comment_details(comment, withhold)`,
`_comment_row(comment, now)`, `_child_row(row, now)`, `_period_children(period)`,
`_has_comments(rows)`, `_text_lines(row, now, depth)`.

## HOW

- `comment_body`: `comment.body` when `comment.trusted`, else
  `f"[untrusted @{comment.author or 'ghost'}] body withheld"` (the form of
  mcp-workspace `formatters.untrusted_prefix`, inlined). Pure; reused by #1838's JSON.
- `row_cells` for a `CommentEntry` (completes the minimal branch step 2 added before the build fallback):
  `(_local(at) if at else "", "", "", who, details)`; who = `"bot"` when
  `comment.failure` else `_human_who(comment.author)`.
- `_comment_details`: failure → `f"❌ {title} {kind}"` plus `f": {error or reason}"`
  when either exists; else `_first_line(comment_body(c) if withhold else c.body)`
  (first non-blank line, stripped). A failure exists only for trusted comments.
- `_comment_row`: `TableRow(row_cells(c, now), "\n".join(c.body.splitlines()[:TOOLTIP_LINES]), c.url)`.
  The hub UI shows every body (read by a human); the dialog escapes tooltips already.
- `_build_row`: children = the build's comments as `_comment_row`s.
- `_period_children(period)`: `sorted([*period.builds, *period.comments], key=row_sort_key)`;
  `table_rows` maps them with `_child_row` (build or comment row).
- `table_rows`: top-level `CommentEntry` → `_comment_row`.
- `timeline_text`: every line via `row_cells(..., withhold=True)`; recursive `_text_lines`.
- Update the `TableRow` docstring (tooltip / url / children of comment rows) and the
  module docstring (untrusted bodies withheld in the text renderer).

## ALGORITHM

```
_text_lines(row, now, depth):
  line = "  |  ".join(row_cells(row, now, withhold=True))
  build → line += "  " + console_url, kids = row.comments, kind "build"
  comment → line += "  " + row.url, kind "comment";  period → kids = _period_children(row)
  if depth: line = "    " * depth + f"{kind}: " + line     # keeps today's "    build: " prefix
  return [line] + lines of each kid at depth + 1
notes: GitHub error; Jenkins error / note (as today); then "Comments: <reason>" if comments_error,
  elif no github_error and not _has_comments(rows): NO_COMMENTS_NOTE;
  "no history" when no rows and none of github_error, jenkins_error, comments_error
```

`_has_comments(rows)`: any top-level `CommentEntry`, any `Period.comments`, any
`BuildEntry.comments` (top level or in a period's builds).

## DATA

`TableRow` unchanged; comment rows have `url` = comment URL, tooltip = first 10 body
lines, no children. Text: one line per comment, indented under its period / build.

## Tests

`tests/services/issue_timeline/test_render.py` (helper building `CommentEntry` directly):

- `comment_body`: trusted → body; untrusted → `[untrusted @mallory] body withheld`;
  no author → `[untrusted @ghost] body withheld`.
- cells: human comment → Who `human · alice`, Details = first non-blank line;
  parsed failure → Who `bot`, Details `❌ Implementation Failed: boom`; Reason fallback;
  neither field → `❌ Implementation Failed`; no `at` → empty Start.
- untrusted comment: `row_cells(..., withhold=True)` Details is the withheld form;
  default (UI) shows the first line.
- `table_rows`: comment row url = comment URL; tooltip = first 10 of 12 lines;
  a period with a build and a comment → children ordered by time; a build's comment
  is its child.
- `timeline_text`: untrusted body text absent everywhere (first line included); comment
  URL present; `    comment: ` under a period, `        comment: ` under a period's build.
- `test_notes`: update the existing cases — events loaded and no comment rows now add
  `NO_COMMENTS_NOTE` after the Jenkins lines (and before `no history`); add cases for
  `comments_error` (`Comments: <reason>`, no "no comments" note) and for a comment row
  present (no note).

`tests/hub/ui/test_history_dialog.py`: the default timeline has no comments, so

- the `dialog.notes.text() == NOTE` assertion expects `f"{NOTE}\n{NO_COMMENTS_NOTE}"`;
- `test_notes_are_hidden_when_there_is_nothing_to_note` passes rows with one
  top-level `CommentEntry` (and `jenkins_note=None`).

## Checks

Besides the unit tests of the changed modules, run the dialog tests with their
marker: the unit filter and the `implement_final` gate both skip them.

```python
mcp__mcp-tools-py__run_pytest_check(markers=["hub_ui_integration"], extra_args=["tests/hub/ui/test_history_dialog.py"])
```
