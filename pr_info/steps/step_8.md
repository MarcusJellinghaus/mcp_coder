# Step 8 — Row action `open_session` (R-50)

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_8.md` only.
> Write the tests first, then the code. Run the checks listed in the summary
> (format, pylint, mypy, fast pytest, lint-imports); all must pass. Produce one
> commit for this step.

## Precondition

`process_eligible_issues` in
`src/mcp_coder/workflows/vscodeclaude/session_launch.py` accepts
`repo_name, repo_config, vscodeclaude_config, max_sessions, current_count,
all_cached_issues, skip_github_install, log_level, outcomes`, and records a
`started` outcome per launched session. If it does not, write one line to
`pr_info/.blocked.txt` and stop.

## WHERE

- Modified: `src/mcp_coder/hub/core/actions/sessions.py`
- Modified: `src/mcp_coder/hub/core/actions/__init__.py` (append `OPEN_SESSION`)
- Tests: `tests/hub/core/actions/test_sessions.py`
- `src/mcp_coder/workflows/vscodeclaude/` is not modified.

## WHAT

```python
INTERVENTION_CONFIRM = (
    "Start an intervention session (automation disabled) on the linked branch "
    "if any, else the default branch?"
)

def _open_applies(row: RowView | None, repo: RepoName | None, snapshot: HubSnapshot) -> bool:
    """True when the cell has an ``open_mode``."""

def _open_confirm(row: RowView | None) -> str | None:
    """launch at capacity → "N/max – start anyway?"; intervention → INTERVENTION_CONFIRM; else None."""

def _open_run(ctx: ActionContext, row: RowView | None) -> ActionResult: ...

OPEN_SESSION = Action(
    id="open_session", label="Open session", order=100, scope="row",
    applies=_open_applies, run=_open_run, confirm=_open_confirm,
    busy_label="opening…", long_running=True,
)
```

## HOW

- Imports from `mcp_coder.workflows.vscodeclaude`: `session_launch.launch_vscode`,
  `session_launch.process_eligible_issues`, `workspace.get_workspace_file_path`,
  `intervention.run_intervention`, `config.load_vscodeclaude_config`.
- The `launch` branch is the cycle's own per-issue path: `process_eligible_issues`
  with a one-issue list and `max_sessions=1, current_count=0` ("start anyway").
  It applies the same eligibility filter, linked-branch check and status
  commands (`is_intervention=False`), and its `get_session_for_issue` check
  prevents a duplicate launch.
- The issue comes from `ctx.snapshot.issues[row.key]`, so there is no fetch.
- `RepoRef` from `ctx.registry.by_full_name(row.key[0])`; `repo_config={"repo_url": ref.repo_url}`.
- Whole `run` under `SESSIONS_LOCK` only (from `..interactive`): no concurrent
  sessions-file writes and no duplicate launch; the action waits behind its
  busy label while a cycle runs. `DETECTION_LOCK` is not taken: nothing in the
  open paths runs session detection, and holding it across git clone / setup
  would stall the `sessions` source for minutes. Taking `SESSIONS_LOCK` alone
  keeps the lock order (sessions lock → `DETECTION_LOCK`) intact.
- Rate limits propagate (engine → `ok=False` with reset time, no pause).
- R-83: every launch writes one `mcp_coder.hub.launch` INFO line, formatted with
  `launch_log.format_outcome` (imported with `launch_log.logger` from
  `..cycles.launch_log`). The `launch` branch logs each outcome collected from
  `process_eligible_issues`. The `intervention` branch records one outcome on
  exit code 0 with `record_outcome(outcomes, ref.full_name, number, "started",
  "intervention")` (`record_outcome` from `...vscodeclaude.types`) and logs it.
  The `workspace` branch opens an existing session and logs nothing. Action
  lines are not change-filtered (no `LaunchLog` memory).

## ALGORITHM (`_open_run`)

```
cell = _cell(row); ref = ctx.registry.by_full_name(row.key[0]); if no cell/mode/ref → ok=False
config = load_vscodeclaude_config()
with SESSIONS_LOCK:
    workspace:    launch_vscode(get_workspace_file_path(config["workspace_base"], Path(cell.folder).name)); ok=True
    launch:       outcomes = []; process_eligible_issues(repo_name=ref.name, repo_config={"repo_url": ref.repo_url},
                      vscodeclaude_config=config, max_sessions=1, current_count=0,
                      all_cached_issues=[ctx.snapshot.issues[row.key]], skip_github_install=False, outcomes=outcomes)
                  ok = any(o.kind == "started" for o in outcomes)  # else "session not started — see hub.log"
    intervention: outcomes = []; ok = run_intervention(ref.name, row.key[1], config, skip_github_install=False) == 0
                  if ok: record_outcome(outcomes, ref.full_name, row.key[1], "started", "intervention")
    for o in outcomes: launch_logger.info("%s", format_outcome(o))   # launch / intervention only
return ActionResult(ok, message, refresh={"sessions": False})
```

`_open_confirm` capacity rule: `cell.open_mode == "launch"` and
`cell.capacity is not None` and `capacity.current >= capacity.max_sessions` →
`f"{current}/{max_sessions} – start anyway?"`.

## DATA

`ActionResult(ok, message, refresh={"sessions": False})`.

## Tests (write first; monkeypatch the G2 names in `actions.sessions`)

- `applies` follows `open_mode`. Cells with `open_mode=None` (2+ sessions,
  `.to_be_deleted`, inactive session, `bot_busy`, `--no-launch`) → not offered.
- `confirm`:
  - `None` for workspace and for launch below capacity or with unknown capacity;
  - `"3/3 – start anyway?"` at capacity;
  - `INTERVENTION_CONFIRM` for intervention;
  - no subprocess.
- `run`:
  - workspace → `launch_vscode` called with `<workspace_base>/<folder name>.code-workspace`
    and no status file argument;
  - launch → `process_eligible_issues` called with `max_sessions=1`,
    `current_count=0`, `all_cached_issues=[issue]`, `skip_github_install=False`;
    `ok` true only when the fake records a `started` outcome;
  - intervention → `run_intervention(ref.name, number, config, skip_github_install=False)`;
    exit code 1 → `ok=False`.
- Launch log (`caplog` on `mcp_coder.hub.launch`):
  - launch with a fake recording one `started` outcome → exactly one INFO line
    `owner/repo#<n> started: <status>`;
  - intervention with exit code 0 → exactly one line `owner/repo#<n> started: intervention`;
    exit code 1 → none;
  - workspace → none.
- Inside the G2 fakes `SESSIONS_LOCK` is held and `DETECTION_LOCK` is free
  (`DETECTION_LOCK.locked() is False`). A held `SESSIONS_LOCK` makes `run`
  wait (events).
- A `GitHubRateLimitError` raised by the fake propagates out of `run` (the engine
  maps it; covered in step 6).
- `OPEN_SESSION in ACTIONS`, `long_running is True`, order before
  `DELETE_SESSION_FOLDER`.
