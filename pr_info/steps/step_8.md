# Step 8 — Show session (bring the VS Code window to front)

## LLM prompt
Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_8.md`) only. Write the tests first, then the code. Run every check in the summary's "Checks" section, including the `hub_ui_integration` run, and fix failures. One commit.

## WHERE
- `src/mcp_coder/workflows/vscodeclaude/detection.py`
- `src/mcp_coder/hub/core/assess/interactive_session.py` (`OpenMode`, `_open_mode`)
- `src/mcp_coder/hub/core/actions/sessions.py`, `actions/__init__.py`
- `src/mcp_coder/hub/core/columns/session.py` (`double_click`)
- Tests: detection tests under `tests/workflows/vscodeclaude/` (the file that tests `_title_binds`), `tests/hub/core/actions/test_sessions.py`, `tests/hub/core/assess/test_interactive_session.py`

## WHAT
```python
def _title_matches(title: str, issue_number: int, repo: str) -> bool   # factored out of _title_binds
def find_session_window(issue_number: int, repo: str) -> int | None     # hwnd or None
def bring_window_to_front(hwnd: int) -> bool
_SW_RESTORE = 9
```
- `OpenMode = Literal["show", "reopen", "launch", "intervention"]` (`"workspace"` removed; the contributor produces `"reopen"` from step 9).
- `SHOW_SESSION = Action(id="show_session", label="Show session", order=95, scope="row", applies=_show_applies, run=_show_run)` — normal pool (`long_running=False`), no `busy_label`.
- `REOPEN_SESSION = Action(id="reopen_session", label="Open session", order=100, scope="row", applies=_reopen_applies, run=_open_run, confirm=_open_confirm, busy_label="opening…", long_running=True)` — `_reopen_applies` is True only for `cell.open_mode == "reopen"`. Same label as Open session, so the right-click menu shows one "Open session" entry for every mode.
- `SESSION_COLUMN.double_click = (SHOW_SESSION.id, REOPEN_SESSION.id)` — never `OPEN_SESSION.id`, so a double-click on an empty Session cell (`"launch"` / `"intervention"` rows) runs nothing.

## HOW
- `find_session_window` takes no lock and touches no module cache: its own `win32gui.EnumWindows` pass; `None` without `win32gui`. `_title_binds` keeps its behaviour by calling `_title_matches` per cached title.
- `_open_mode`: `"show"` for a known, single live, active session (no duplicate live session; a `.to_be_deleted` sibling is ignored, same rule as step 7's `SessionCell.folder` / `git`) — **not** blocked by `--no-launch` or a closed issue. All other modes keep today's rules (still blocked by `--no-launch`). Delete `OPEN_SESSION`'s `"workspace"` branch.
- `OPEN_SESSION`: `_open_applies` returns True only for `cell.open_mode in {"launch", "intervention"}`; `"reopen"` is `REOPEN_SESSION`'s. `_open_run` (shared by both actions) returns `ActionResult(ok=False, message="nothing to open")` for any mode other than `"launch"` / `"intervention"` / `"reopen"` before branching, so `"show"` never reaches `_open_intervention`, also under `--no-launch`. Its `"reopen"` branch arrives in step 9; until then `"reopen"` also returns `"nothing to open"`.
- `_show_run`: no `SESSIONS_LOCK` / `DETECTION_LOCK`. Window found and raised → ok; else open the session's workspace file with `launch_vscode(get_workspace_file_path(config["workspace_base"], Path(folder).name))` (VS Code focuses the open window).
- Register `SHOW_SESSION` in `ACTIONS` before `OPEN_SESSION`, and `REOPEN_SESSION` right after `OPEN_SESSION`.

## ALGORITHM
```
find_session_window:
  hwnds = []; EnumWindows(cb) where cb appends hwnd if IsWindowVisible and _title_matches(GetWindowText(hwnd), n, repo)
  for hwnd in hwnds:
      pid = GetWindowThreadProcessId(hwnd)[1]
      if psutil.Process(pid).name().lower() in VSCODE_PROCESS_NAMES: return hwnd   (psutil errors → skip)
  return None
bring_window_to_front: if IsIconic(hwnd): ShowWindow(hwnd, 9); SetForegroundWindow(hwnd); True (any exception → False)
```

## DATA
`ActionResult(ok=True, message="brought #N to front" | "opened <folder>", refresh={"sessions": False})`.

## Tests
- `_title_matches` keeps the boundary rules (`[#1342` ≠ #134, `mcp_coder_utils` ≠ `mcp_coder`).
- `find_session_window` with monkeypatched `win32gui` / `win32process` / `psutil`: match → hwnd; non-Code owner → `None`; `HAS_WIN32GUI=False` → `None`; does not read or write `_vscode_window_cache` / `_vscode_pids_cache`.
- Action: applies only to `"show"`; under `--no-launch` still applies; fallback calls `launch_vscode`; no lock is taken (assert `SESSIONS_LOCK` is free during `run` via a fake).
- `OPEN_SESSION` with `open_mode == "show"` (with and without `--no-launch`): `applies` is False, and `run` returns `ok=False` without calling `run_intervention` / `process_eligible_issues` (monkeypatched, assert not called).
- Parametrized over `open_mode` (`"show"`, `"reopen"`, `"launch"`, `"intervention"`, `None`): `REOPEN_SESSION.applies` only for `"reopen"`; `OPEN_SESSION.applies` only for `"launch"` / `"intervention"`.
- `SESSION_COLUMN.double_click == (SHOW_SESSION.id, REOPEN_SESSION.id)`; UI: double-click on an empty Session cell of a `"launch"` row sends no action.

## Commit
`feat(hub): Show session brings the VS Code window to front`
