# Summary — #1995: the assessment alone decides on restarts; an issue that can't be loaded is unknown

Step 2 of epic #1993 (base branch `epic/session-restart`). Step 1 (#1994, PR #2000) is merged into the epic branch: restart is already split into `_prepare_restart` / `launch_session_window` / `_restart_session`.

Read the issue (#1995) for the full decision table (decisions 1–11), the constraints and the list of affected tests. This plan implements them in four steps.

## Goal

All rules on whether a session may restart live in the assessment (`build_assessments` → `decide`). `restart_closed_sessions` trusts the `RESTART` decision: it neither checks the issue's state, status or labels again nor fetches issues.

## Architectural / design changes

### 1. "Unknown" is decided in one place, before any staleness check

`build_assessments` (`workflows/vscodeclaude/assessment.py`) gets one helper, `_known_issue`. It returns the session's issue and the repo's issue dict, or `None`. `None` means unknown facts (`_UNKNOWN_FACTS`):

| Case | Today | New |
|---|---|---|
| cache `None` or `{}` | all-clear facts → can `RESTART` | unknown |
| issue missing, `fetch_missing=False` | unknown | unknown (unchanged) |
| issue missing, single fetch fails or doesn't return it | live `is_session_stale` call → `RESTART` or `DELETE` | unknown |
| issue missing, single fetch finds it | known facts | known facts; the fetched issues are merged into `cache[repo]` (existing entries win) |
| cached issue with `number == 0` or a state other than `open` / `closed` | `DELETE` ("stale") | unknown (also on the hub path) |

So `_issue_facts` always gets a real issue plus its repo dict. `is_session_stale` then always gets a cache and never reaches its live-call branch. That branch stays in `status.py` for other callers.

`build_assessments` still does no disk writes. With `fetch_missing=True` it may add the fetched issues to the caller's cache dict. That dict is then read by restart and the launch phase (CLI), or by `build_eligible_issues_with_branch_check` (`collect_status`).

### 2. New `no_status_label` flag (decision 3)

- It lives on `IssueFacts` and `IssueState` (default `False`) and is passed through `assess_issue_state` like `unknown`.
- It means the issue has no `status-*` label at all (`not status_labels(issue["labels"])`).
- `decide`: a `RESTART` with the flag and no open native blocker becomes `SKIP` / `"no status label"`. The check comes right after the unknown check and before the time guard, so it also applies with `user_requested=True`. A `DELETE` stays `DELETE`; with an open native blocker the result stays `HOLD`.
- `is_eligible` stays `True` for this flag and for unknown.
- `reopen_refusal` checks the flag last and returns `"no status label"`. This also refuses dirty folders.
- `SessionAssessment._flatten` writes the flag only when it is set.

### 3. Restart only executes (`workflows/vscodeclaude/session_restart.py`)

Removed:
- the closed / status / on-hold checks and the `number == 0` check
- `_restart_issue` (inlined as a plain cache lookup) and `_fetch_missing_issue`
- `_build_cached_issues_by_repo`, `_RestartRun.labels`
- the `restart preparation failed` step name, since nothing can raise there any more

Changed:
- `cached_issues_by_repo` becomes a required parameter. Restart only reads it.
- An issue missing from it skips the session with `"issue data missing"` (decision 9).
- Restart still reads the status for the branch rule and to store a changed status, and never stores an empty one.
- The "repo not in config" check stays (decision 6).
- The `dict(cache)` copies in `cycle.py` and `interactive_ops.py` go away, because nothing writes to the cache on those paths any more.

### 4. Hub text for a session whose folder is gone (decisions 10, 11)

`_folder_gone_action` in `hub/core/assess/next_action.py` reads the existing global fact `LAUNCH_PREVIEW`. With Launch interactive on, an eligible, unblocked issue with known facts shows:

- `link a branch` (yellow), when its key is in `preview.needs_branch`
- `queued: no free session slot`, when it is in `preview.eligible` and `cell.capacity` shows all slots taken
- `new session starts shortly`, when it is in `preview.eligible` and a slot is free
- `nothing to do — removed shortly` in every other case, including no preview

Keys are compared ignoring case. No new GitHub call, no `ctx.status_rows`.

### Unchanged on purpose

- Queued deletes (decision 5).
- Rate-limit propagation.
- The live-call branch and the no-status warning of `is_session_stale`.
- Unknown status names still count as ineligible.

## Files

### Modified — source

- `src/mcp_coder/workflows/vscodeclaude/assessment_layers.py`: `IssueFacts.no_status_label`, `NO_STATUS_LABEL_REASON`, `assess_issue_state`, `decide` and its docstring, the `unknown` comment
- `src/mcp_coder/workflows/vscodeclaude/types.py`: `IssueState.no_status_label`, `_flatten`, the `unknown` comment
- `src/mcp_coder/workflows/vscodeclaude/session_reopen.py`: `reopen_refusal`
- `src/mcp_coder/workflows/vscodeclaude/assessment.py`: `_known_issue`, `build_assessments`, `_issue_facts`, docstrings
- `src/mcp_coder/workflows/vscodeclaude/session_restart.py`: removals described above, `restart_closed_sessions` signature and docstring
- `src/mcp_coder/workflows/vscodeclaude/cycle.py`: drop the cache copy and its comment
- `src/mcp_coder/hub/core/cycles/interactive_ops.py`: drop the cache copy and its comment
- `src/mcp_coder/hub/core/assess/next_action.py`: `_folder_gone_action`, `_session_action`, the `GONE_RESTART` docstring
- `src/mcp_coder/hub/core/sources/issue_cache.py`: `LaunchPreview` docstring

### Modified — docs

- `docs/hub/data-model.md`: G-10, the "session issue facts" row, the `next_action` row, the `LaunchPreview` row
- `docs/hub/data-inventory/row-view.md`: the `next_action` row
- `docs/hub/data-inventory/session.md`: the `issue_state` row

### Tests

- New `tests/workflows/vscodeclaude/test_assessment_issue_rules.py`: the rules removed from restart, as one parametrized table through `build_assessments`
- Modified, in `tests/workflows/vscodeclaude/`:
  - `test_assessment_unknown.py`, `test_assessment_issue_facts.py`, `test_assessment_orchestration.py`, `test_assessment_layers_decide.py`
  - `test_types.py` or `test_assessment_unknown.py` (flatten)
  - `test_session_reopen.py`
  - `test_session_restart_closed_sessions.py`, `test_session_restart_branch_integration.py`, `test_session_restart_lifecycle.py`, `test_session_restart_skip_reasons.py`, `test_session_restart_issue_status.py`, `test_session_restart_prepare.py`
  - `test_closed_issues_integration.py`, `test_rate_limit_reraise.py`
- Deleted: `tests/workflows/vscodeclaude/test_session_restart_cache.py`
- Modified, in `tests/hub/core/assess/`: `next_action_rows.py`, `test_next_action.py`, `test_next_action_turn.py`
- New `tests/hub/core/assess/test_next_action_folder_gone.py`: decisions 10 and 11

## Steps

1. [step_1.md](./step_1.md): `no_status_label` flag in the pure layers, `decide`, `reopen_refusal`, `_flatten`
2. [step_2.md](./step_2.md): unknown facts in `build_assessments` (`_known_issue`, merge write-back), rule tests moved into the assessment
3. [step_3.md](./step_3.md): restart only executes; checks, fetch and cache builder removed
4. [step_4.md](./step_4.md): hub folder-gone text from the launch preview and free slots; hub docs
