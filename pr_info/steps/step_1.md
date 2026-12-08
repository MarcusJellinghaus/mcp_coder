# Step 1 — Column order, tree decoration in Title, `double_click` as id tuple

## LLM prompt
Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_1.md`) only. Write the tests first, then the code. Run every check in the summary's "Checks" section, including the `hub_ui_integration` run, and fix failures. One commit.

## WHERE
- `src/mcp_coder/hub/core/columns/base.py`, `basic.py`, `pr.py`, `jenkins.py`, `__init__.py`
- `src/mcp_coder/hub/ui/main_window.py`
- Tests: `tests/hub/core/columns/test_basic.py`, `test_pr.py`, `test_jenkins.py`, `test_tasks.py`, `tests/hub/ui/test_window_actions.py`, `tests/hub/ui/test_pr_column.py`, and any UI test that assumes Issue is column 0
- Docs: `docs/hub/requirements.md` R-10 (order Repo, Issue, Title, …)

## WHAT
- `ColumnSpec.double_click: tuple[str, ...] = ()` (was `str | None = None`).
- Orders: `REPO_COLUMN.order = 10`, `ISSUE_COLUMN.order = 20`, `TITLE_COLUMN.order = 30`, `PR_COLUMN.order = 44` (was 45, shared with Jenkins), `JENKINS_COLUMN.order = 45`; Status 40, Next Action 50, Tasks 60 unchanged. Reorder the `COLUMNS` list to match (cosmetic).
- Tuples: Issue `(OPEN_ISSUE.id,)`, Status `(REFRESH_ISSUE.id,)`, PR `("open_pr",)`, Jenkins `("open_console",)`.
- `HubMainWindow._first_applicable(self, row: RowView, action_ids: Sequence[str]) -> Action | None`
- `_setup_tree`: `tree.setTreePosition(<title column index>)`, `tree.setIndentation(_INDENT)` with `_INDENT = 11`.

## HOW
- `_on_double_click` uses `_first_applicable(row, spec.double_click)` and `_trigger`s it.
- The title column index is `next(i for i, s in enumerate(self._columns) if s.id == "title")`.

## ALGORITHM
```
def _first_applicable(row, ids):
    applicable = {a.id: a for a in self._row_actions(row)}
    for action_id in ids:
        if action_id in applicable: return applicable[action_id]
    return None
```

## DATA
- `double_click` empty tuple = no double-click action.

## Tests
- Column order of `sorted(COLUMNS, key=order)` starts with `repo, issue, title, status, pr, jenkins`; orders are unique. (Step 7 extends this test to `repo, issue, title, status, pr, jenkins, session, next_action`.)
- Double-click ids are tuples (update existing asserts).
- UI: double-click with `double_click=("missing", "go")` runs `go` (first applicable wins); `tree.treePosition()` equals the Title column; `tree.indentation() == 11`.

## Commit
`feat(hub): Repo/Issue/Title column order, tree decoration in Title`
