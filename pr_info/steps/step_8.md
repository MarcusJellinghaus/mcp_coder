# Step 8 — `--minimized`: option, parser, `execute_hub`, CLI docs

## LLM prompt
Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_8.md`).
Implement step 8 only: write the tests first, then the code, then run the checks
listed in the summary (incl. the `hub_ui_integration` tests) until all pass. This
step is exactly one commit. `run_hub` reads the flag in step 11, not here.

## WHERE
- `src/mcp_coder/hub/core/options.py`
- `src/mcp_coder/cli/interactive_parsers.py` (`add_hub_parser`)
- `src/mcp_coder/cli/commands/hub.py` (`execute_hub`)
- `docs/cli-reference.md`
- Tests: `tests/cli/commands/test_hub.py`, `tests/hub/ui/test_app.py`

## WHAT
```python
@dataclass(frozen=True)
class HubOptions:
    no_launch: bool = False
    minimized: bool = False
```
- `add_hub_parser`: `--minimized`, `action="store_true"`,
  help `"Start in the tray with the window hidden (not saved)"`.
- `execute_hub`: `HubOptions(no_launch=args.no_launch, minimized=args.minimized)`
  — copy only (D-24), never persisted.
- `docs/cli-reference.md` (≈ line 474): `mcp-coder hub [--no-launch] [--minimized]`
  plus one sentence: "`--minimized` starts with only the tray icon visible; without
  a system tray the window is shown. Not saved." Keep the file from growing by
  more than ~2 lines.
- `tests/hub/ui/test_app.py::fake_build_engine`: relax
  `assert options == HubOptions()` to `assert isinstance(options, HubOptions)` so
  step 11 can pass `HubOptions(minimized=True)`.

## DATA
`HubOptions(minimized=True)`; `hub.json` never contains it.

## Tests (write first)
`tests/cli/commands/test_hub.py`:
- parametrise the `execute_hub` test over `minimized` too:
  `Namespace(no_launch=…, minimized=…)` → `run_hub` called with the matching
  `HubOptions`. Add `minimized=False` to every other `Namespace(...)` in the file.
- parser: `hub --minimized` → `args.minimized is True`; default `False`.
