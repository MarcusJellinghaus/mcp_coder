# Step 7 — Row action `delete_session_folder` (force-delete, R-65)

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_7.md` only.
> Write the tests first, then the code. Run the checks listed in the summary
> (format, pylint, mypy, fast pytest, lint-imports); all must pass. Produce one
> commit for this step.

## WHERE

- New: `src/mcp_coder/hub/core/actions/sessions.py`
- Modified: `src/mcp_coder/hub/core/actions/__init__.py` (append `DELETE_SESSION_FOLDER`)
- New tests: `tests/hub/core/actions/test_sessions.py`

## WHAT

```python
def _cell(row: RowView | None) -> SessionCell | None:
    """Return the row's ``SESSION_CELL``; ``None`` for no row / no cell."""

def _delete_applies(row: RowView | None, repo: RepoName | None, snapshot: HubSnapshot) -> bool:
    """True when the cell says ``can_delete``."""

def _delete_confirm(row: RowView | None) -> str | None:
    """Folder and git status; dirty → "uncommitted changes will be lost". No subprocess."""

def _delete_run(ctx: ActionContext, row: RowView | None) -> ActionResult: ...

DELETE_SESSION_FOLDER = Action(
    id="delete_session_folder", label="Force-delete session folder", order=110,
    scope="row", applies=_delete_applies, run=_delete_run,
    confirm=_delete_confirm, busy_label="deleting…", long_running=True,
)
```

## HOW

- Imports: `SESSION_CELL`, `SessionCell` (`..assess.interactive_session`);
  `session_change_locks`, `snapshot_cache` (`..interactive`); from
  `mcp_coder.workflows.vscodeclaude`: `assessment.build_assessments`,
  `cleanup.delete_session_folder`, `config.load_vscodeclaude_config`,
  `sessions.load_sessions_strict`.
- Re-assessment is needed because the snapshot verdict can be ~10 s old. It runs
  under both locks: `session_change_locks()` (no `stop`, so a plain blocking
  wait that yields `True`) held for the whole `run`.
- `refresh={"sessions": False}` so the row updates at once.
- A rate limit from `build_assessments` (`GET /user`) propagates; the engine turns
  it into `ok=False` with the reset time, without a pause.

## ALGORITHM (`_delete_run`)

```
cell = _cell(row); if cell is None or cell.folder is None: return ok=False "no session"
with session_change_locks():
    session = next((s for s in load_sessions_strict()["sessions"] if s["folder"] == cell.folder), None)
    if session is None: return ok=False "session no longer exists", refresh sessions
    verdict = build_assessments([session], snapshot_cache(ctx.snapshot, ctx.registry, [session]),
                                fetch_missing=False, decision_log_level=logging.DEBUG)[session["folder"]].verdict
    if verdict.active: return ok=False "session is active again — not deleted"
    deleted = delete_session_folder(session, load_vscodeclaude_config()["workspace_base"])
return ActionResult(ok=deleted, message="deleted <folder>" | "<folder> is locked — queued in .to_be_deleted for retry",
                    refresh={"sessions": False})
```

Confirm text:

```
Delete session folder?
<folder>
Git: <git>
[Uncommitted changes will be lost.]   # only when git == "Dirty"
```

## DATA

`ActionResult(ok, message, refresh={"sessions": False})`. A locked folder gives
`ok=False` so the status bar shows the message.

## Tests (write first; monkeypatch the G2 names in `actions.sessions`)

- `applies`: true only for a cell with `can_delete=True`; false without a cell
  and without a row.
- `confirm`: contains folder and git; the dirty warning only for `"Dirty"`; no
  subprocess (`subprocess.run` patched to raise).
- `run`:
  - inactive re-assessment → `delete_session_folder` called with the session and
    `workspace_base`, `ok=True`;
  - active re-assessment → not called, `ok=False`;
  - session gone from the file → `ok=False`;
  - `delete_session_folder` returning `False` → `ok=False`, message mentions
    `.to_be_deleted`.
- During `build_assessments` and `delete_session_folder` both `SESSIONS_LOCK` and
  `DETECTION_LOCK` are held (asserted inside the fakes).
- Shared lock: while a test thread holds `SESSIONS_LOCK`, `run` blocks before
  calling `build_assessments`, and continues after release (events).
- `DELETE_SESSION_FOLDER in ACTIONS`, `long_running is True`, `scope == "row"`.
