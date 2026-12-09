# Summary — #1661 Hub: assignment and Next Action texts

Issue #1661 (split from #1660, epic #1666) has four parts:

1. **"Assign to me"**: a right-click row action.
2. **Clearer Next Action texts** with attention levels. The Session column shows the session's state; Next Action says what to do or what happens next.
3. **"Assigned to" column**: optional, hidden by default.
4. **Stronger "clean" check** for vscodeclaude session folders: unpushed commits and stashes count as Dirty.

The issue body is the requirements source. Its §2 table defines every Next Action text and attention level. Read it next to these steps.

## Design decisions (KISS review)

| Topic | Decision |
|---|---|
| Dirty reason | One value, `DirtyReason = Literal["uncommitted", "unpushed", "stash"]`, picked in that order. The check stops at the first hit. |
| Git check placement | `get_folder_git_state(path) -> (status, reason)` lives in `workflows/vscodeclaude/status.py`. `get_folder_git_status` wraps it and keeps its `str` return. `get_working_tree_status` (upstream, shared) is unchanged. |
| Git commands | The existing `get_working_tree_status` checks file changes. Then `git_status(--porcelain=v2 --branch --show-stash)` checks ahead / gone upstream / stash. `git_branch(-r --contains HEAD)` runs only when the branch has no upstream. All three come through the `mcp_workspace_git` shim. No network. |
| "Would delete" | `would_delete(assessment)` in `vscodeclaude/assessment.py` reuses `_decide_unguarded` (one decision matrix, no drift). It excludes unknown facts and `NO_WINDOW`. "No longer needed" is simply `not issue_state.is_eligible`. |
| `SessionCell` additions | `dirty_reason`, `launch_interactive` (D-28 `cycle_repos("interactive")` holds for the row's repo) and `queued` (the launch why-line is a "queued: …" text). Nothing else. |
| `StatusInfo` addition | One `step: str \| None`: the first `vscodeclaude.commands` entry (e.g. `/issue_analyse`), else `STEP_OF_LABEL[name]` for bot statuses (e.g. `implement`), else `None`. |
| Next Action contributor | `next_action.py` stays. Its order changes 300 → 330 (after `interactive_session` 310 and `awaiting_blocker` 320), and `_action` is rewritten as one first-match chain. |
| Hold text | One helper for every held row: `on hold: blocked by #N[, #M]` (short refs), or `on hold: label <name>`. `status-01b` adds the why-line `re-analysis once it closes`. `awaiting_blocker` no longer writes `next_action`. |
| `retrying — see tooltip` | Same trigger conditions as today's `sessions error` / `sessions unknown` texts. Only the wording and the yellow level change. |
| `--no-launch` | Needs no code: `cycle_repos` returns `()`, so the rows show the "(off)" texts. |
| Assigned-to cell | A plain `tuple[str, ...]` of logins, with the current user shown as `me`. The `status` contributor writes it. |
| Bot queued tooltip | One why-line: `LAUNCH_BOT_OFF` (from `jenkins_mismatch`, added only if not already there), else `waits for the Launch bot`. |
| CLI | `ACTION_DISPLAY`, the CLI status strings and `Decision.reason` stay (D-94). |

## Architectural / design changes

- **vscodeclaude (shared with the CLI, D-94)**:
  - "Dirty" now also means unpushed commits (ahead of upstream, or a never-pushed branch with commits on no remote branch) or a non-empty stash.
  - A gone upstream counts as pushed.
  - Every existing Dirty protection now covers these folders too: never auto-deleted, SKIP "dirty", no automatic reopen, Force-delete warns.
  - `SessionAssessment` gains a `dirty_reason` field.
  - `reopen_closed_session`'s dirty message names the reason.
- **Hub assess pipeline**:
  - The Next Action text moves after the session cell (order 330) and now reads `SESSION_CELL`, the session assessment, the status label and the assignment.
  - The hub no longer shows the CLI's `StatusRow.action` strings. It still uses the row *kinds* (`create`, `create_untrusted`, `needs_branch`).
- **Hub actions**: a new row action `assign_me`, menu only. It writes through `IssueManager.edit_issue`, then `refresh_issue_in_cache`, and returns the refreshed issue as the replacement fact.
- **Hub columns**: a new hidden `assigned_to` column.

## Files

Created:
- `src/mcp_coder/hub/core/actions/assign.py` — `ASSIGN_ME`
- `src/mcp_coder/hub/core/columns/assignees.py` — `ASSIGNED_TO_COLUMN`
- `tests/workflows/vscodeclaude/test_folder_git_state.py`
- `tests/hub/core/actions/test_assign.py`
- `tests/hub/core/columns/test_assignees.py`

Modified (source):
- `src/mcp_coder/mcp_workspace_git.py` — re-export `git_status`, `git_branch`
- `src/mcp_coder/workflows/vscodeclaude/status.py` — `DirtyReason`, `DIRTY_REASON_TEXT`, `get_folder_git_state`
- `src/mcp_coder/workflows/vscodeclaude/types.py` — `SessionAssessment.dirty_reason`
- `src/mcp_coder/workflows/vscodeclaude/assessment.py` — `build_assessments`, `assess_session`, `would_delete`
- `src/mcp_coder/workflows/vscodeclaude/session_reopen.py` — `dirty_reopen_message`
- `src/mcp_coder/hub/core/assess/interactive_session.py` — `SessionCell` fields, Git tooltip line
- `src/mcp_coder/hub/core/actions/sessions.py` — reason-aware confirms
- `src/mcp_coder/hub/core/labels.py` — `StatusInfo.step`
- `src/mcp_coder/hub/core/assess/next_action.py` — the text chain, order 330
- `src/mcp_coder/hub/core/assess/awaiting_blocker.py` — why-lines only
- `src/mcp_coder/hub/core/assess/hold.py` — docstring
- `src/mcp_coder/hub/core/assess/__init__.py` — contributor list order
- `src/mcp_coder/hub/core/assess/status.py` — `ASSIGNEES` cell
- `src/mcp_coder/hub/core/actions/__init__.py` — register `ASSIGN_ME`
- `src/mcp_coder/hub/core/columns/__init__.py` — register the column

Modified (tests):
- `tests/workflows/vscodeclaude/test_folder_git_status.py`
- `tests/workflows/vscodeclaude/test_status_display.py`
- `tests/workflows/vscodeclaude/test_assessment_orchestration.py`
- `tests/workflows/vscodeclaude/test_assessment_unknown.py`
- `tests/workflows/vscodeclaude/test_assessment_layers.py`
- `tests/workflows/vscodeclaude/test_session_reopen.py`
- `tests/hub/core/assess/test_interactive_session.py`
- `tests/hub/core/actions/test_sessions.py`
- `tests/hub/core/actions/test_sessions_reopen.py`
- `tests/hub/core/test_labels.py`
- `tests/hub/core/assess/test_next_action.py`
- `tests/hub/core/assess/test_awaiting_blocker.py`
- `tests/hub/core/assess/test_hold.py`
- `tests/hub/test_awaiting_blocker_loop.py`
- `tests/hub/core/test_engine_sessions.py`
- `tests/hub/test_real_data_probe.py`
- `tests/hub/core/assess/test_status.py`
- `tests/hub/core/columns/test_basic.py`
- `tests/hub/core/columns/test_filter_values.py`
- `tests/hub/core/actions/test_merge.py` (only if its order list needs it)

Modified (docs):
- `docs/hub/requirements.md`
- `docs/hub/data-model.md`
- `docs/hub/data-inventory/row-view.md`
- `docs/hub/data-inventory/session.md`
- `docs/coordinator-vscodeclaude.md`

## Steps

1. `step_1.md` — Stronger clean check in vscodeclaude (`get_folder_git_state`, `SessionAssessment.dirty_reason`, reopen message).
2. `step_2.md` — The hub shows the dirty reason (`SessionCell.dirty_reason`, Session tooltip, Force-delete / reopen confirms).
3. `step_3.md` — Next Action inputs: `SessionCell.launch_interactive` / `queued`, `StatusInfo.step`, vscodeclaude `would_delete`.
4. `step_4.md` — Next Action texts (new chain, order 330, `awaiting_blocker` trimmed).
5. `step_5.md` — "Assign to me" row action.
6. `step_6.md` — "Assigned to" column.
7. `step_7.md` — Docs.

Every step: run tests first (TDD), then `run_format_code`, `run_mypy_check`, `run_ruff_check`, and pytest with the unit filter from `.claude/CLAUDE.md` on the changed modules' tests. One commit per step.
