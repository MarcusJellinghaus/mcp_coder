# Step 1 — `UNASSIGN_ME` row action, tests and R-50 docs

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement this step
> (`pr_info/steps/step_1.md`) for issue #1663. Write the tests first
> (TDD), then the implementation, then the docs change. Keep `ASSIGN_ME`'s
> behaviour and messages unchanged. Run mypy, ruff and the targeted pytest
> file (`tests/hub/core/actions/test_assign.py`, unit filter), then the full
> unit suite once. Produce exactly one commit.

## Precondition

`IssueManager.edit_issue` in the installed mcp-workspace accepts
`remove_assignees` (MarcusJellinghaus/mcp-workspace#473). If mypy reports an
unexpected keyword `remove_assignees` on the `edit_issue` call, write one line
to `pr_info/.blocked.txt` and stop.

## WHERE

- `src/mcp_coder/hub/core/actions/assign.py`
- `src/mcp_coder/hub/core/actions/__init__.py`
- `tests/hub/core/actions/test_assign.py`
- `docs/hub/requirements.md` (§6 Actions, R-50)

## WHAT

In `assign.py` (imports unchanged):

```python
def _editable(row: RowView | None, snapshot: HubSnapshot) -> bool:
    """Return whether the row's open issue can have my assignment changed."""

def _applies(row: RowView | None, repo: RepoName | None, snapshot: HubSnapshot) -> bool:
    # existing; now: row is not None and row.assignment == "none" and _editable(row, snapshot)

def _applies_unassign(row: RowView | None, repo: RepoName | None, snapshot: HubSnapshot) -> bool:
    # row is not None and row.assignment == "me" and _editable(row, snapshot)

def _edit_me(ctx: ActionContext, row: RowView | None, *, remove: bool) -> ActionResult:
    """Assign or unassign the current user and re-read the issue into the cache."""
    # body = today's _run, generalised by `remove`

def _run(ctx: ActionContext, row: RowView | None) -> ActionResult:
    return _edit_me(ctx, row, remove=False)

def _run_unassign(ctx: ActionContext, row: RowView | None) -> ActionResult:
    return _edit_me(ctx, row, remove=True)

UNASSIGN_ME = Action(
    id="unassign_me",
    label="Unassign me",
    order=125,
    scope="row",
    applies=_applies_unassign,
    run=_run_unassign,
    busy_label="unassigning…",
)
```

No `confirm`, no tooltip for `UNASSIGN_ME`. `ASSIGN_ME` and `_confirm` stay as
they are (only `applies`/`run` now go through the helpers).

Module docstring: first line names both actions (`assign_me` /
`unassign_me`); add one sentence that unassigning makes the issue's session
ineligible, so the Launch interactive cycle later removes a clean, inactive
session folder.

## HOW

- `actions/__init__.py`: `from .assign import ASSIGN_ME, UNASSIGN_ME`; insert
  `UNASSIGN_ME` into `ACTIONS` directly after `ASSIGN_ME`.
- `_editable` holds the checks `_applies` has today minus the assignment test:
  issue in `snapshot.issues` with `state == "open"`, `_me(snapshot)` truthy,
  `SESSION_CELL` present and not `no_launch`.
- `_edit_me` calls `_applies_unassign` / `_applies` (by `remove`) where today's
  `_run` calls `_applies`.

## ALGORITHM (`_edit_me`)

```
verb = "unassign" if remove else "assign"
if no_launch: return not-ok f"{verb} disabled (--no-launch)"
resolve me, ref, issue; if missing or not applies: return not-ok f"nothing to {verb}"
edited = IssueManager(repo_url).edit_issue(n, remove_assignees=[me] if remove else add_assignees=[me])
  number == 0 -> f"{verb} failed — see hub.log"; (me in assignees) == remove -> f"GitHub did not {verb} @{me}"
  exception -> log warning, f"{verb} error: {exc}"
re-read via refresh_issue_in_cache; on error: patched snapshot issue as fact, refresh = {}, message += " — cache refresh failed: …"
```

The fallback comment from today's `_run` (`assign.py:124`) moves into
`_edit_me` with verb-neutral wording: replace "still holds the unassigned
entry" with "still holds the pre-edit entry".

Success messages: assign keeps `f"assigned #{n} to @{me}"`; unassign uses
`f"unassigned @{me} from #{n}"`. Log lines: `"Hub {verb}: …"` (assign's
existing wording kept: `"Hub assign: issue #%d assigned to @%s"`; unassign:
`"Hub unassign: @%s removed from issue #%d"`).

Pass the keyword explicitly (no `**kwargs` dict) so mypy checks the call:

```python
edited = (
    manager.edit_issue(number, remove_assignees=[me])
    if remove
    else manager.edit_issue(number, add_assignees=[me])
)
```

## DATA

`ActionResult`, as `ASSIGN_ME` today:

- success: `ok=True`, `message`, `refresh={ISSUE_CACHE: False}` (or `{}` after
  a failed re-read), `issues={key: Fact(issue_data, read_at)}`,
  `memory={key: lambda m: dataclasses.replace(m, refreshed_at=read_at)}`;
- failure: `ok=False`, `message`, no facts, no refresh.

## Tests (write first) — `tests/hub/core/actions/test_assign.py`

Add an `# --- unassign` section reusing `_row`, `_cell`, `_snapshot`, `_ctx`,
`_patch`, `FakeGitHub`, `KEY`, `LOGIN`. Only test what differs from assign;
the shared fallback / re-read-failure / exception / `number == 0` paths are
already covered by the assign tests.

1. `test_unassign_applies_to_my_open_row` — `_row(assignment="me")` → `True`.
2. `test_unassign_applies_false` — parametrized:
   `assignment="none"`, `assignment="other"`, closed, no `ME` fact, empty `me`,
   `_cell(no_launch=True)`, `cells=CellMap()`.
3. `test_unassign_run_success` — `_patch(edited=make_issue(1, assignees=["other"]), refreshed=make_issue(1, assignees=["other"], title="Fresh"))`
   (co-assigned case): `ok`, message `f"unassigned @{LOGIN} from #1"`,
   `edit_calls == [(1, {"remove_assignees": [LOGIN]})]`, one refresh call,
   fact is the refreshed issue, `refresh == {ISSUE_CACHE: False}`, memory
   stamps `refreshed_at`.
4. `test_unassign_run_fails_when_still_assigned` — returned assignees
   `[LOGIN.lower()]` → `ok is False`, no facts/memory/refresh.
5. `test_unassign_run_no_launch` — `ok is False`, message
   `"unassign disabled (--no-launch)"`, no manager / edit / refresh calls.
6. `test_unassign_run_nothing_to_unassign` — parametrized over the
   `_applies_unassign` gate: `_row(assignment="none")`,
   `_row(assignment="me", repo_name="other")` (unconfigured repo), `None`;
   `ok is False`, message `"nothing to unassign"`, `edit_calls` empty.
7. Registry: extend `test_assign_me_follows_refresh_issue_in_actions` (or add a
   sibling test): `ACTIONS[ACTIONS.index(ASSIGN_ME) + 1] is UNASSIGN_ME`;
   `UNASSIGN_ME.id == "unassign_me"`, `label == "Unassign me"`,
   `scope == "row"`, `inline is False`, `confirm is None`,
   `busy_label == "unassigning…"`. Change
   `orders.count(ASSIGN_ME.order) == 1` to `== 2`.

All existing assign tests must pass unchanged.

## Docs — `docs/hub/requirements.md` R-50

- Add "unassign me" to the action list after "assign to me".
- Add one sentence after the Assign to me sentence:
  "**Unassign me** applies to open rows where the current user is an assignee
  (also when others are assigned); no confirmation. The issue's session then
  becomes ineligible and is removed by the Launch interactive cycle once it is
  inactive and clean. Hidden and refused under `--no-launch`."

## Checks

- `mcp__mcp-tools-py__run_mypy_check`
- `mcp__mcp-tools-py__run_ruff_check`
- `mcp__mcp-tools-py__run_pytest_check` with the unit-filter markers and
  `extra_args=["tests/hub/core/actions/test_assign.py"]`, then the full unit
  suite once.
- `mcp__mcp-tools-py__run_format_code` before the commit.

## Commit

`feat(hub): add Unassign me row action (#1663)` — code, tests and docs together.
