# Step 9 — Reopen a closed session

## LLM prompt
Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_9.md`) only. Write the tests first, then the code. Run every check in the summary's "Checks" section, including the `hub_ui_integration` run, and fix failures. One commit.

Precondition: `restart_closed_sessions` in `src/mcp_coder/workflows/vscodeclaude/session_restart.py` takes `(assessments, cached_issues_by_repo=None, restarted=None, outcomes=None)` and looks up each stored session's assessment by `session["folder"]`. If not, write one line to `pr_info/.blocked.txt` and stop.

## WHERE
- `src/mcp_coder/workflows/vscodeclaude/session_restart.py` (`skip_reasons` sink)
- `src/mcp_coder/workflows/vscodeclaude/sessions.py` (`clear_session_last_active`)
- `src/mcp_coder/workflows/vscodeclaude/session_reopen.py` (entry point)
- `src/mcp_coder/hub/core/assess/interactive_session.py` (`"reopen"` mode)
- `src/mcp_coder/hub/core/actions/sessions.py` (reopen branch + confirm)
- `src/mcp_coder/hub/core/interactive.py` (module docstring: `DETECTION_LOCK` is always taken inside `SESSIONS_LOCK`)
- Tests: restart tests under `tests/workflows/vscodeclaude/`, `tests/workflows/vscodeclaude/test_session_reopen.py`, `tests/hub/core/actions/test_sessions.py`, `tests/hub/core/assess/test_interactive_session.py`
- Docs: `docs/hub/data-inventory/session.md` (reopen; deliberate change per D-94)

## WHAT
```python
def restart_closed_sessions(..., skip_reasons: dict[str, str] | None = None) -> list[VSCodeClaudeSession]
def clear_session_last_active(folder: str) -> None             # sets last_active = None

class ReopenResult(NamedTuple):
    ok: bool
    message: str

def reopen_copy(session: VSCodeClaudeSession, status: str | None) -> VSCodeClaudeSession
def reopen_closed_session(session: VSCodeClaudeSession, assessment: SessionAssessment,
                          cached_issues_by_repo: dict[str, dict[int, IssueData]]) -> ReopenResult
```
- `OpenMode` already has `"reopen"` and `REOPEN_SESSION` already exists (step 8); this step makes the contributor produce `"reopen"` and adds `_open_run`'s reopen branch.

## HOW
- `skip_reasons[folder] = <reason>` next to each existing skip log after the RESTART check (repo not configured, issue fetch failed, closed, status needs no session, ignore label, branch skip reason, workspace file missing, launch error). Not added to `outcomes`.
- `_open_mode`: `"reopen"` for a known single live session that is not active, when `--no-launch` is off and `cell.refusal is None`. "Single live session" = exactly one part that is not `.to_be_deleted` (a `.to_be_deleted` sibling is ignored), the same part that supplies `SessionCell.folder` / `git`, text and refusal (step 7).
- `_open_run` (run by `REOPEN_SESSION`), reopen branch (inside the existing `with SESSIONS_LOCK:`):
  ```
  session = stored session with cell.folder (load_sessions_strict) → else "session no longer exists"
  cache = snapshot_cache(ctx.snapshot, ctx.registry, [session])
  issue = cache.get(session["repo"], {}).get(number)
  copy = reopen_copy(session, get_issue_status(issue) if issue else None)
  with DETECTION_LOCK:
      assessment = build_assessments([copy], cache, fetch_missing=False, decision_log_level=DEBUG)[folder]
  result = reopen_closed_session(session, assessment, cache)
  ```
  Log a launch line on success. Return `ActionResult(ok, message, refresh=_REFRESH_SESSIONS)`.
- `_open_confirm` for `"reopen"`: `"Reopen session for #N?\nFolder: <folder> · Git: <git> · VS Code and Claude will start in this folder."`; when `cell.git == "Dirty"` it adds the line `"opened as is (uncommitted changes) — session files not updated"`. The confirm is where the user sees the dirty-path notice: `_action_done` shows only failed results, so the success `ActionResult` message is never displayed.

## ALGORITHM (`reopen_closed_session`)
```
if (refusal := reopen_refusal(assessment, session["issue_number"])): return (False, refusal)
folder = session["folder"]
if assessment.git_status == "Dirty":
    ws = workspace file of folder; missing → (False, "workspace file missing")
    pid = launch_vscode(ws, Path(folder)); update_session_pid(folder, pid, restarted_at=now); clear_session_last_active(folder)
    return (True, "opened as is (uncommitted changes) — session files not updated")
if assessment.decision.action != RESTART: return (False, assessment.decision.reason)
skips = {}; restarted = restart_closed_sessions({folder: assessment}, cached_issues_by_repo, skip_reasons=skips)
if restarted: clear_session_last_active(folder); return (True, f"reopened session for #{n}")
return (False, skips.get(folder, "not reopened — see hub.log"))
```
`reopen_copy`: shallow copy with `last_active=False` and `status=status` when given (stale sessions then decide RESTART; `restart_closed_sessions` reads the stored session and writes the new status itself).

## DATA
`ReopenResult(ok, message)`; the action's message is `result.message`.

## Tests
- `skip_reasons` filled per skip path; `outcomes` unchanged.
- `reopen_closed_session` with monkeypatched `restart_closed_sessions` / `launch_vscode` / `update_session_pid`: refused (no calls); dirty → launch + pid + `last_active` cleared, no restart; RESTART → restart called with the cached issues and `last_active` cleared; restart skipped → reason from `skip_reasons`.
- `reopen_copy` sets `last_active=False` and the current status; original unchanged.
- Contributor: closed eligible → `"reopen"`; `--no-launch` → `None`; refused → `None` with refusal.
- 1 live (closed, eligible) + 1 `.to_be_deleted`: `open_mode == "reopen"`, `cell.folder` / `cell.git` are the live part's values, and `_open_confirm` names that folder and does not contain `Git: None`.
- Action: `DETECTION_LOCK` is held only during `build_assessments` (fakes record lock state); confirm text.
- `_open_confirm` in `"reopen"` mode, parametrized over `cell.git`: `"Dirty"` → contains "opened as is (uncommitted changes) — session files not updated"; `"Clean"` → does not contain it.

## Commit
`feat(hub): reopen a closed session from the Session column`
