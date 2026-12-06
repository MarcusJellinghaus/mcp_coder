# Step 1 — `mcp-coder hub` command, minimal `run_hub`, contracts, deptry, CLI docs

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_1.md`. Implement step 1
> only: tests first, then the code, then run all checks listed under "Rules for every
> step" in the summary. Produce exactly one commit.

## Precondition

Run `mcp__mcp-tools-py__run_pytest_check(extra_args=["tests/hub/ui/test_qt_smoke.py"], markers=["hub_ui_integration"])`
— it must pass (not skip). Also `from mcp_coder.mcp_workspace import file_lock, FileLockTimeout`
must import. If either fails: write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- Create `src/mcp_coder/cli/commands/hub.py`
- Create `src/mcp_coder/hub/ui/app.py`
- Modify `src/mcp_coder/cli/interactive_parsers.py`, `src/mcp_coder/cli/main.py`,
  `src/mcp_coder/cli/command_catalog.py`
- Modify `.importlinter`, `pyproject.toml`
- Modify `docs/cli-reference.md`, `tests/cli/commands/test_help.py`
- Create `tests/cli/commands/test_hub.py`, `tests/hub/ui/test_app.py`

## WHAT

```python
# cli/commands/hub.py
INSTALL_HINT = 'mcp-coder hub needs PySide6. Install with: pip install "mcp-coder[hub]"'
_QT_PACKAGES = frozenset({"PySide6", "shiboken6"})

def execute_hub(args: argparse.Namespace) -> int: ...

# cli/interactive_parsers.py
def add_hub_parser(subparsers: Any) -> None: ...   # "hub", help=COMMAND_DESCRIPTIONS["hub"], --no-launch store_true

# hub/ui/app.py
def run_hub(options: HubOptions) -> int: ...
```

## HOW

- `cli/commands/hub.py` imports `HubOptions` from `...hub.core.options` at module level.
  `run_hub` is imported inside the `try` of `execute_hub`:
  `from ...hub.ui.app import run_hub  # noqa: PLC0415  # optional extra`.
  No engine, settings or logging wiring in `cli`.
- `cli/main.py`: `from .commands.hub import execute_hub`, `add_hub_parser(subparsers)`
  right after `add_icoder_parser(subparsers)`, dispatch
  `elif args.command == "hub": return execute_hub(args)`.
- `command_catalog.py`: `"hub": "Open the hub window over all configured repos"` in
  `COMMAND_DESCRIPTIONS`; append `"hub"` to the INTERACTIVE DEVELOPMENT list.
- `hub/ui/app.py` (first PySide6 import in `src/`): `QApplication.instance()` or a new
  `QApplication(sys.argv[:1])`; `engine = build_engine(options, lambda _s: None)`;
  a `QMainWindow` titled "mcp-coder hub" with an empty `QTreeView` as central widget;
  `engine.start()`, `window.show()`, `code = app.exec()`, `engine.stop()` in `finally`.
  Later steps replace the window and the callback.
- `.importlinter`:
  - `layered_architecture`: replace the comment line "H1b adds …" by the ignore line
    `mcp_coder.cli.commands.hub -> mcp_coder.hub.**` (comment: lazy `hub.ui` import and
    `HubOptions`).
  - `pyside6_library_isolation`: add `ignore_imports =` with
    `mcp_coder.hub.ui.** -> PySide6`; update the header comment (no "H1b adds").
- `pyproject.toml` `[tool.deptry.per_rule_ignores]`: `DEP002 = ["mcp-tools-py"]`; remove
  the comment line "PySide6: declared in [hub], … (H1b removes this entry)".
- `docs/cli-reference.md` (stay < 750 lines):
  - Interactive development table: append
    ``| [`hub`](#hub) | Open the hub window over all configured repos |``.
  - New `### hub` section after `### vscodeclaude status` (≤ 15 lines): one paragraph
    (PySide6 window listing the active issues of all configured repos, refreshed in
    the background, next action per row; needs `pip install "mcp-coder[hub]"`; one
    instance at a time), usage block `mcp-coder hub [--no-launch]`, one line on
    `--no-launch` (Launch interactive / bot off for this run, not saved), one line on
    `hub.json` and `logs/hub.log` in the user app data folder, then `---`.
- `tests/cli/commands/test_help.py`: add `"hub"` to `expected_commands`, count 27.

## ALGORITHM

```
execute_hub(args):
    options = HubOptions(no_launch=args.no_launch)
    try:
        from ...hub.ui.app import run_hub
        return run_hub(options)
    except ImportError as exc:
        if exc.name not in _QT_PACKAGES: raise
        print(INSTALL_HINT, file=sys.stderr); return 1
```

## DATA

- `execute_hub` → `run_hub`'s exit code, or `1` with the hint.
- `args.no_launch: bool` (default `False`).

## Tests (write first)

`tests/cli/commands/test_hub.py` (Qt-free; fake the submodule with
`monkeypatch.setitem(sys.modules, "mcp_coder.hub.ui.app", fake_module)` where
`fake_module = types.ModuleType(...)` with a `run_hub` attribute):
- `--no-launch` → `run_hub` receives `HubOptions(no_launch=True)`; without it
  `HubOptions()`; the return value is passed through.
- `run_hub` raising `ModuleNotFoundError(name="PySide6")` and `name="shiboken6"` → returns
  1, stderr contains `Install with: pip install "mcp-coder[hub]"`.
- `name="PySide6.QtSvg"` and `name="other"` → the `ImportError` propagates.
- Parser: `hub --no-launch` sets `command == "hub"` and `no_launch is True`.

`tests/hub/ui/test_app.py` (`hub_ui_integration`, per-module importorskip):
- Patch `mcp_coder.hub.ui.app.build_engine` to return a local stub with `start()` /
  `stop()` recording calls; `QTimer.singleShot(0, QApplication.quit)`; `run_hub(HubOptions())`
  returns 0, the stub was started and stopped.

Existing tests that must pass: `tests/docs/test_cli_reference.py`,
`tests/cli/commands/test_help.py`, `tests/cli/test_help_anti_drift.py`.
Also run `run_lint_imports_check`, `run_tach_check`, `run_deptry_check`.
