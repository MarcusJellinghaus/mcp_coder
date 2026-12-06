# Step 18 — Run verify

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_18.md`. Implement step 18
> only: tests first, then the code, then run all checks listed under "Rules for every
> step" in the summary (including the `hub_ui_integration` run). Produce exactly one
> commit.

## WHERE

- Modify `src/mcp_coder/hub/core/actions/menu.py` (`RUN_VERIFY`)
- Modify `src/mcp_coder/hub/core/actions/__init__.py` (register)
- Modify `src/mcp_coder/hub/core/ui_registry.py` (`MENU_ENTRIES`)
- Create `src/mcp_coder/hub/ui/text_dialog.py`
- Modify `src/mcp_coder/hub/ui/extensions/__init__.py` (`UI_ACTIONS["run_verify"]`)
- Modify `tests/hub/core/actions/test_menu.py`, `tests/hub/core/test_ui_registry.py`
- Create `tests/hub/ui/test_text_dialog.py`

## WHAT

```python
# hub/core/actions/menu.py
VERIFY_TIMEOUT_SECONDS = 300
VERIFY_COMMAND = [sys.executable, "-m", "mcp_coder", "verify"]
def _run_verify(ctx: ActionContext, row: RowView | None) -> ActionResult
RUN_VERIFY = Action(id="run_verify", label="Run verify", order=50, scope="global",
                    applies=_always, run=_run_verify)

# ui_registry.py
MenuEntry("Settings", "run_verify", "Run verify", 30, "run_verify")

# hub/ui/text_dialog.py
def show_text_dialog(title: str, text: str, parent: QWidget | None = None) -> QDialog
def show_verify_output(result: ActionResult, key: IssueKey | None,
                       repo: RepoName | None, engine: HubEngineLike,
                       run_action: RunAction) -> None
```

## HOW

- `_run_verify` runs on the action worker (the engine's action pool) through
  `mcp_coder.utils.subprocess_runner.execute_command(VERIFY_COMMAND,
  timeout_seconds=VERIFY_TIMEOUT_SECONDS)` — the hub never imports `cli`.
- `show_text_dialog`: non-modal `QDialog` with a read-only `QPlainTextEdit` (monospace)
  and a Close button, `WA_DeleteOnClose`, `show()`; returns the dialog. Reusable by F12.
- `show_verify_output`: handlers also run for `ok=False` (step 10); without a payload
  (timeout / start failure, message already in the status bar) it returns; else
  `show_text_dialog("Verify", str(result.payload), QApplication.activeWindow())`.
- `UI_ACTIONS["run_verify"] = show_verify_output`.
- `text_dialog.py` imports `HubEngineLike` / `RunAction` from the Qt-free
  `hub/ui/base.py`, never from `extensions` (which imports `text_dialog`; one-way, no
  import cycle).

## ALGORITHM

```
_run_verify(ctx, row):
    res = execute_command(VERIFY_COMMAND, timeout_seconds=300)
    if res.timed_out: return ActionResult(ok=False, message="verify timed out after 300 s")
    if res.execution_error: return ActionResult(ok=False, message=f"verify failed to start: {res.execution_error}")
    return ActionResult(ok=True, message=f"verify exited with {res.return_code}", payload=res.stdout + res.stderr)
```

## DATA

- `payload: str` — the combined verify output; any exit code is `ok=True` (the output
  is what the user wants to read).

## Tests (write first)

`tests/hub/core/actions/test_menu.py` (Qt-free, `execute_command` patched in
`hub.core.actions.menu`):
- called with `[sys.executable, "-m", "mcp_coder", "verify"]` and `timeout_seconds=300`;
- exit 1 with output → `ok=True`, payload = output; timeout → `ok=False` with message;
  execution error → `ok=False`.
- `RUN_VERIFY` registered; `MENU_ENTRIES` lists Settings → Repos…, Open config, Run verify.

`tests/hub/ui/test_text_dialog.py` (`hub_ui_integration`):
- `show_text_dialog("T", "line")` → read-only text edit with `"line"`.
- Settings → Run verify in a window (runner scripted `run_verify` → ok, payload
  `"verify output"`) opens a dialog showing that text (`qtbot.waitUntil`).
