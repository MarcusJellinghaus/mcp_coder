# Step 3 — Log the settings notice after the hub's handlers are attached

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement **this step only**
> (`pr_info/steps/step_3.md`) for issue #1723. Steps 1–2 are done
> (`SettingsStore.load_problem` and `SettingsStore.log_load_problem()` exist).
> TDD: write the test first, then add one call in `HubEngine.start()`. Run the
> quality checks, then format and commit once.

## Precondition

If `SettingsStore` in `src/mcp_coder/hub/core/settings.py` has no
`log_load_problem` method, write one line to `pr_info/.blocked.txt` and stop.

## If #1722 merged first

If the launch-log handler from #1722 (`hub-launch.log`, logger-name prefix
filter) already exists, also add `mcp_coder.hub.core.settings` to its prefix
filter, so the reset / restore notice is written to `hub-launch.log` too. Add
the matching test (see Tests). If it does not exist, skip this: #1722 wires it.

## WHERE

- `src/mcp_coder/hub/core/engine.py` — `HubEngine.start()`
- `tests/hub/core/test_engine_log_handlers.py`
- Only if #1722 merged first: the launch-log handler module and its test file

## WHAT

No new functions. `HubEngine.start()` calls `self._store.log_load_problem()`.

## HOW

- Place the call right after the `for handler in self._log_handlers.values():
  root.addHandler(handler)` loop (root level already lowered to at most INFO),
  before `warn_once.install()`, so the WARNING reaches `hub.log` and the log
  buffer.
- Extend the `start()` docstring: "logs the settings load problem, if any,
  once the handlers are attached".
- No change to `core/app.py` or `ui/app.py`.

## ALGORITHM

```text
start():
    lower root level; attach handlers
    self._store.log_load_problem()      # new
    install warn-once filter; ... (unchanged)
```

## DATA

One `logging.LogRecord`, level WARNING, logger name `mcp_coder.hub.core.settings`,
message starting with `SettingsLoadProblem.text()`.

## Tests (write first, `tests/hub/core/test_engine_log_handlers.py`)

- `test_settings_load_problem_reaches_hub_handlers_after_start`:
  - write `tmp_path / "hub0.json"` (the file the first `engine_factory` engine
    loads) with `b"\x00" * 16` (no `.bak`); do not pass `settings=` — the
    factory's `settings` is a `Mapping` it `json.dumps` into that file;
  - a list-collecting `logging.Handler` subclass (level NOTSET) passed as
    `engine_factory(log_handlers={"capture": handler})`;
  - before `start()`: the handler holds no record; after `start()`: exactly one
    WARNING record from `mcp_coder.hub.core.settings` whose message contains
    `defaults loaded`.
- `test_no_settings_notice_without_load_problem`: valid / missing `hub.json` →
  no record from `mcp_coder.hub.core.settings` at WARNING after `start()`.
- Only if #1722 merged first: the launch-log handler's prefix filter accepts a
  WARNING record from `mcp_coder.hub.core.settings`, and with an all-NUL
  `hub.json` the notice (`defaults loaded`) appears in `hub-launch.log` after
  `start()`.

## Quality checks

- `mcp__mcp-tools-py__run_pytest_check` with the unit-marker filter and
  `extra_args=["tests/hub/core/test_engine_log_handlers.py"]`
- `mcp__mcp-tools-py__run_mypy_check`, `mcp__mcp-tools-py__run_ruff_check`
- `mcp__mcp-tools-py__run_format_code`, then one commit:
  `fix(hub): log the hub settings reset after the log handlers attach`
