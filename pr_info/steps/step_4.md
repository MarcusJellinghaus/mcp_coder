# Step 4 — Startup log lines in `run_hub`, architecture doc

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_4.md`) only. Steps 1–3 are done (`current_about()` exists in `hub/ui/window_chrome.py`).
> TDD: add the test to `tests/hub/ui/test_app.py` first, then change `src/mcp_coder/hub/ui/app.py`, then the doc bullet.
> Run the checks listed at the end, then the full unit suite once; all must pass. One commit for the step.

## WHERE

- Modified: `src/mcp_coder/hub/ui/app.py`
- Modified: `tests/hub/ui/test_app.py` (module already marked `hub_ui_integration`)
- Modified: `docs/hub/architecture.md` — §2 Where things go, one line on the new `hub.core` → `mcp_workspace_git` dependency; §6 Logging, one bullet after **Start level**

## WHAT

No new function. In `run_hub`, inside the inner `try`, right after `_apply_saved_log_level(engine)`:

```python
for line in current_about().log_lines:
    logger.info("%s", line)
```

Add one sentence to the `run_hub` docstring: after the saved log level is applied, the version and environment lines are logged at INFO.

## HOW

- Import: `from .window_chrome import current_about`.
- `logger` is the existing `logging.getLogger(__name__)` (`mcp_coder.hub.ui.app`).
- Placement after `_apply_saved_log_level` so the lines reach `hub.log` and the log dock at the saved level. With a saved WARNING / ERROR level they are not written (accepted in the issue).

## ALGORITHM

```
engine.start()
_apply_saved_log_level(engine)
for line in current_about().log_lines: logger.info("%s", line)
```

## DATA

Logged records (INFO, logger `mcp_coder.hub.ui.app`):

1. `mcp-coder hub <version> (Python <x.y.z>, Qt <x.y.z>)`
2. `environment: <sys.prefix>, mcp-coder <install text>`

## Tests

Shared fixture (`fixture_run_engine` in `tests/hub/ui/test_app.py`): also `monkeypatch.setattr(app_module, "current_about", lambda: _STUB_ABOUT)`, with a module-level `_STUB_ABOUT = AboutInfo(text="", log_lines=("mcp-coder hub 9.9.9 (Python 3.0.0, Qt 6.0.0)", "environment: stub-prefix, mcp-coder installed → stub-dir"))`. Existing `run_hub` tests then read no real package metadata and no git HEAD.

`test_startup_logs_version_and_environment_once(run_engine, caplog)`:

- Uses the fixture's stub (no real lookups).
- `caplog.set_level(logging.INFO, logger="mcp_coder.hub.ui.app")`; `QTimer.singleShot(100, QApplication.quit)`; `run_hub(HubOptions()) == 0`.
- Among `caplog.records` from `mcp_coder.hub.ui.app`: each of the two `_STUB_ABOUT.log_lines` appears exactly once, at INFO, in that order.

## Doc

`docs/hub/architecture.md` §2, in the G0 list of `tach.toml` entries (after the `tach.toml` bullet), one line:

`- tach.toml: mcp_coder.hub may depend on mcp_coder.mcp_workspace_git — hub.core/about.py reads the checkout HEAD (get_latest_commit_sha) for Help → About.`

`docs/hub/architecture.md` §6, new bullet after **Start level**:

`- **Startup lines:** right after the saved level is applied, run_hub logs two INFO lines — mcp-coder version with Python and Qt, then sys.prefix and the mcp-coder install (editable with checkout HEAD, git install, or PyPI / wheel). Help → About shows the same data (hub/core/about.py).`

(Format with backticks as the surrounding bullets do.)

## Checks

- `run_pytest_check(markers=["hub_ui_integration"], extra_args=["tests/hub/ui/test_app.py"])`
- `run_mypy_check`, `run_ruff_check`
- Full unit suite once: `run_pytest_check(markers=[<unit filter from CLAUDE.md>])`
- `run_format_code` before the commit.

Commit message: `feat(hub): log version and environment at startup`
