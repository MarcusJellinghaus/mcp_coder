# Summary — #1590 Hub: Tasks column with open / total checkbox tasks

Part of epic #1561 (step T1, Phase 3), requirement R-110, decision D-21.

## Goal

Show, for any issue, how many checkbox tasks in its body are open out of the
total (`5 open / 12`, `done / 12`, empty without checkboxes), in a **Tasks**
column that is hidden by default and can be shown from the header's column
chooser. Counted from the cached `body`: no GitHub call is added.

## Architectural / design changes

No new extension point and no change to the engine, `RowView`, `ColumnSpec` or
the UI code. The feature is three plug-ins into the registries H1a / H1b built:

| Layer (data-model §3) | New piece | Registered in |
|---|---|---|
| pure helper | `hub/core/tasks.py`: `TaskCount`, `count_tasks(body)` | — |
| 2b row contributor | `hub/core/assess/tasks.py`: `TASKS` cell key, `TasksContributor` (order 130) | `hub/core/assess/__init__.py` `CONTRIBUTORS` |
| 3 view | `hub/core/columns/tasks.py`: `TASKS_COLUMN` (order 60, `default_visible=False`) | `hub/core/columns/__init__.py` `COLUMNS` |

Design decisions (all from the issue, simplified per KISS review):

- **Parser** reuses mcp-workspace's public `is_task_line` unchanged, plus its
  `CHECKBOX_PATTERN` to find where the task text starts. Both come through the
  shim `workflow_utils/task_tracker.py` (`mcp_workspace_isolation` contract);
  `CHECKBOX_PATTERN` is added to the shim.
- **Parser algorithm (simplified):**
  1. one regex removes HTML comments from the whole body: a closed
     `<!--…-->` always; an unclosed `<!--` to the end only when it starts a
     line (as GitHub renders it), so a mid-line / inline-code `<!--` without
     `-->` does not drop later tasks;
  2. `splitlines()`; each line is `lstrip(" \t>")`-ed, which removes both
     indentation and blockquote prefixes;
  3. the only state is "inside a ``` / ~~~ fence" (a backtick fence opens only
     when no backtick follows on its line; closing fence: same char, at
     least as long, nothing after it; unclosed runs to the end);
  4. a line needs a list marker (`-` / `*` / `+` / `1.` / `1)`), the text after
     it goes to `is_task_line`.
  Accepted edge cases (documented in the docstring): indented `- [ ]` counts;
  `<!--` inside a code fence counts as a comment (unclosed at a line start:
  the rest of the body is dropped); a mid-line `<!--` closed by a later `-->`
  removes the text between; whatever `is_task_line`
  accepts beyond GitHub (`- [ ]` with no text, `- [ ]x`) counts.
- **Data:** `TaskCount(open, total, open_items: tuple[str, ...])` stored as the
  `TASKS` cell (`CellKey[TaskCount]`), set only when there is at least one task.
  No new `RowView` field.
- **Memo (stated exception to contributor purity):** two dicts
  `{IssueKey: (body, TaskCount | None)}`. A new publish is detected by
  `ctx is not self._last_ctx` (`AssessContext` is built once per publish); then
  `_previous, _current = _current, {}`. Lookup in `_previous`, hit only when the
  stored body equals the new body; every result is stored in `_current`. So
  after a publish the memo holds only that publish's keys. No lock: every
  publish runs on the single `hub-publish` worker.
- **Column:** text `N open / M` or `done / M`; sort key `(1, open, total)`,
  blanks `(0, 0, 0)` (like PR / Jenkins); tooltip = up to 5 open tasks, then
  `… N more`, each line cut to 80 characters (`text[:79] + "…"`), then
  `html.escape`d, returned as `"<qt>" + "<br>".join(lines)`; `None` without a
  cell or without open tasks. `parts=frozenset({ISSUE})`, no filter values, no
  background.
- **Hidden by default, also for users with a saved table:** already H1b
  behaviour — `persistence.restore_table` leaves a column missing from the saved
  state at its spec default; visibility is saved as
  `table.columns.tasks.visible`. No UI code change.

## Files

Created:

- `src/mcp_coder/hub/core/tasks.py`
- `src/mcp_coder/hub/core/assess/tasks.py`
- `src/mcp_coder/hub/core/columns/tasks.py`
- `tests/hub/core/test_tasks.py`
- `tests/hub/core/assess/test_tasks.py`
- `tests/hub/core/columns/test_tasks.py`
- `tests/hub/ui/test_tasks_column.py`

Modified:

- `src/mcp_coder/workflow_utils/task_tracker.py` (re-export `CHECKBOX_PATTERN`)
- `src/mcp_coder/hub/core/assess/__init__.py` (register contributor)
- `src/mcp_coder/hub/core/columns/__init__.py` (register column)
- `tests/hub/core/assess/test_next_action.py` (`test_contributor_spec`)
- `tests/hub/core/columns/test_basic.py` (column id list, `default_visible`)
- `tests/hub/ui/test_main_window.py` (column-chooser check)
- `docs/hub/data-model.md` (§4.2 `tasks` row)
- `docs/hub/data-inventory/issue.md` (`tasks` row: `open_items`)
- `docs/hub/data-inventory/row-view.md` (`cells` row: drop T1 from
  "missing: F2, F3, T1")

Not touched: `tests/hub/conftest.py` (file-size limit; tests build issues as
`{**make_issue(n), "body": ...}`), `hub/core/columns/base.py`,
`tests/hub/ui/test_scale.py` (F8 #1580 edits those).

## Steps

1. Parser `count_tasks` / `TaskCount` + `CHECKBOX_PATTERN` in the shim.
2. `TasksContributor` + `TASKS` cell + memo + scale check; register; update
   `test_contributor_spec`.
3. `TASKS_COLUMN`; register; update `test_basic` and `test_main_window`.
4. `hub_ui_integration` test for the column chooser and persistence + doc
   fixes.

## Notes for every step

- Run the checks from `.claude/CLAUDE.md` (pylint, pytest with `-n auto` and the
  fast-unit marker filter, mypy), plus `run_lint_imports_check` and
  `run_format_code` before the commit.
- `hub_ui_integration` tests need PySide6, which the MCP check environment does
  not have: they are skipped locally (`importorskip`) and run in CI.
