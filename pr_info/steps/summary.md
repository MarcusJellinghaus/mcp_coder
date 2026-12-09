# Summary — #1663 Hub: Unassign me (right-click menu)

## Goal

Add an **"Unassign me"** row action to the hub's right-click menu, the
counterpart of "Assign to me" (`ASSIGN_ME`, #1661). It removes the current user
from the row's issue on GitHub, re-reads the issue into the shared disk cache,
and asks for an `issue_cache` refresh so the launch preview and status rows
update.

## Architectural / design changes

- **No new module, no new layer.** `UNASSIGN_ME` lives in
  `src/mcp_coder/hub/core/actions/assign.py` next to `ASSIGN_ME` and is
  registered in `ACTIONS` right after it (`actions/__init__.py`).
- **One shared write path.** The existing `_run` of `ASSIGN_ME` becomes a
  shared private helper `_edit_me(ctx, row, *, remove: bool)`. Both actions
  call it. It keeps the exact fact path of `ASSIGN_ME`:
  1. refuse under `ctx.options.no_launch`;
  2. login from `snapshot.global_facts[ME]`;
  3. `IssueManager(...).edit_issue(n, add_assignees=[me])` or
     `edit_issue(n, remove_assignees=[me])` through the
     `mcp_coder.mcp_workspace_github` shim (never PyGithub directly);
  4. success = `number != 0` and `me` in / not in the returned assignees
     (casefolded);
  5. `refresh_issue_in_cache(...)` writes the disk cache and is the
     replacement fact (it keeps `blocked_by` / `sub_issues`);
  6. fallback when the re-read fails: snapshot issue with the returned
     assignees patched in, and **no** `issue_cache` refresh;
  7. stamp `memory` `refreshed_at`.
  All texts are built from one `verb` (`"assign"` / `"unassign"`); the
  existing `ASSIGN_ME` messages stay byte-identical.
- **Shared applies precondition.** `_editable(row, snapshot)` holds the checks
  both actions need (row and issue exist, issue open, `me` known, session cell
  present and not `no_launch`). `_applies` adds `assignment == "none"`,
  `_applies_unassign` adds `assignment == "me"` — so the two actions never
  apply to the same row, and "Unassign me" is offered on co-assigned rows too.
- **No confirm, no tooltip** for `UNASSIGN_ME`. Busy label `unassigning…`.
  `order=125` (same as `ASSIGN_ME`; `order` only matters for inline actions,
  the menu lists actions in registry order).
- No change to the engine, sources, assessment, vscodeclaude or UI code: the
  existing `issue_cache` refresh and the session assessment already turn an
  unassigned issue's session ineligible.

## Files

| File | Change |
|---|---|
| `src/mcp_coder/hub/core/actions/assign.py` | modify — `_editable`, `_applies_unassign`, `_edit_me`, `UNASSIGN_ME`; `_run` delegates to `_edit_me` |
| `src/mcp_coder/hub/core/actions/__init__.py` | modify — import and register `UNASSIGN_ME` after `ASSIGN_ME` |
| `tests/hub/core/actions/test_assign.py` | modify — unassign tests; registry test updated |
| `docs/hub/requirements.md` | modify — R-50 mentions "Unassign me" |

No files or folders are created besides these plan files.

## Steps

1. [step_1.md](./step_1.md) — `UNASSIGN_ME` action, tests and R-50 docs (one commit).
