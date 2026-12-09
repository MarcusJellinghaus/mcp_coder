# Step 5 — "Assign to me" row action

## LLM prompt
Read `pr_info/steps/summary.md` and §1 of issue #1661, then implement this step (`pr_info/steps/step_5.md`). Step 3 is done: `SessionCell.launch_interactive` exists. Write the tests first, then the code. Run format, mypy, ruff, and pytest with the unit filter on the test files below. Make one commit.

## WHERE
- New: `src/mcp_coder/hub/core/actions/assign.py`
- `src/mcp_coder/hub/core/actions/__init__.py` — import `ASSIGN_ME` and add it to `ACTIONS` right after `REFRESH_ISSUE`. The menu follows list order.
- Tests:
  - new: `tests/hub/core/actions/test_assign.py`
  - check: `tests/hub/core/actions/test_merge.py` (unique action orders); `tests/hub/ui/test_window_actions.py` (row menu entries, if it lists them)

## WHAT
```python
ASSIGN_CONFIRM = "Assigning this issue may start a VS Code session."

def _me(snapshot: HubSnapshot) -> str | None                       # snapshot.global_facts[ME].value
def _applies(row: RowView | None, repo: RepoName | None, snapshot: HubSnapshot) -> bool
def _confirm(row: RowView | None) -> str | None
def _run(ctx: ActionContext, row: RowView | None) -> ActionResult

ASSIGN_ME = Action(
    id="assign_me", label="Assign to me", order=<unused order, e.g. 125>, scope="row",
    applies=_applies, run=_run, confirm=_confirm, busy_label="assigning…",
)  # inline=False: menu only
```
Imports:
- `IssueManager`, `RepoIdentifier`, `refresh_issue_in_cache`, `IssueData` from `mcp_coder.mcp_workspace_github`
- `ME` from `..sources.issue_cache`
- `SESSION_CELL` from `..assess.interactive_session`
- `utc_now` from `..rate_budget`

## ALGORITHM
```
_applies: row and row.assignment == "none"; issue = snapshot.issues.get(row.key) open;
          _me(snapshot) non-empty; cell = SESSION_CELL present and not cell.no_launch
_confirm: ASSIGN_CONFIRM if cell.launch_interactive and row.status and row.status.session_eligible and not row.held else None
_run: no_launch → fail "assign disabled (--no-launch)"; not _applies / no repo ref (registry.by_name) → fail "nothing to assign"
      try: mgr = IssueManager(repo_url=ref.repo_url); edited = mgr.edit_issue(n, add_assignees=[me])
           edited["number"] == 0 → fail "assign failed — see hub.log"
           me (casefolded) not in edited["assignees"] → fail f"GitHub did not assign @{me}"
           data = refresh_issue_in_cache(RepoIdentifier.from_full_name(ref.full_name), mgr, n)
      except Exception (broad, logged warning) → fail f"assign error: {exc}"
      fact = data or {**snapshot issue, "assignees": edited["assignees"]} → ok
```

## DATA
- Success: `ActionResult(ok=True, message=f"assigned #{n} to @{me}", issues={key: Fact(fact, read_at)}, memory={key: lambda m: dataclasses.replace(m, refreshed_at=read_at)}, refresh={ISSUE_CACHE: False})`. This is the same memory stamp as `refresh_issue`. The `issue_cache` refresh rebuilds `LAUNCH_PREVIEW` and the status rows from the cache that `refresh_issue_in_cache` just wrote, so the row shows its create texts right after assigning. Import it as `actions/refresh.py` does: `from ..sources.issue_cache import SOURCE_NAME as ISSUE_CACHE` (together with `ME`).
- Failure: `ActionResult(ok=False, message=...)` with no facts.

## Tests (`test_assign.py`, patching `assign.IssueManager` and `assign.refresh_issue_in_cache`)
- `applies`:
  - True for an unassigned open row with `ME` set.
  - False for an assigned row, a closed issue, no `ME` fact or an empty `ME`, and `cell.no_launch`.
- `confirm`:
  - The text when Launch interactive is on, the status is session-eligible and the row is not held.
  - `None` when any one of those is missing.
- `run`:
  - Success returns the refreshed entry, and `edit_issue` was called with `add_assignees=[me]`.
  - Success requests `refresh == {ISSUE_CACHE: False}`; a failed result requests no refresh.
  - `refresh_issue_in_cache` returns `None` → the snapshot issue patched with the returned assignees.
  - `edit_issue` raises → `ok=False`.
  - `number == 0` → `ok=False`.
  - `me` missing from the assignees → `ok=False`.
  - `refresh_issue_in_cache` raises → `ok=False`.
  - `options.no_launch` → `ok=False`, and nothing is called.
- Registry: `ASSIGN_ME` follows `REFRESH_ISSUE` in `ACTIONS`, and `inline` is False.
