# Summary — #1949 Unit tier: fix or re-mark the truly slow unit tests

Part of the test-tiers epic #1945.

## Goal

The unit tier stays in-process with fakes at every boundary. Tests that start
a real process or use another repo's real code either become in-process fakes
or move to a new `<boundary>_integration` marker. Only test code, test
configuration and docs change; no production module under `src/` changes.

## Architectural / design changes

- **Two new pytest markers**, both ending in `integration` so mcp-tools-py's
  `test@quick` excludes them and `test@unattended` gives them a group:
  - `toolkit_integration` — tests that load and run the real toolkit through
    the `mcp_coder.toolkits` entry-point registry.
  - `crash_logging_integration` — tests that start a real Python subprocess
    to prove crash-log behaviour (native crash, at-exit cleanup).
- **CI wiring**: both markers run in `ci.yml`'s `integration-tests` job and
  are excluded from its `unit-tests` job. The local unit filter (CLAUDE.md,
  PyCharm run config, timing `.bat`) excludes them too.
- **First real entry-point test**: until now the autouse `_resolvable_formatter`
  fixture patches the registry lookup for every test, so the real path
  (entry point → load → describe → run) was never tested. A single
  `toolkit_integration` + `real_toolkit_config` smoke test now covers it, and
  `upstream-compat-check.yml` runs it against the latest main of the upstream
  packages. It replaces two unit tests that ran the real `PythonToolkit` with
  the registry patched. The shape of the toolkit's findings is left to the
  contract test in mcp-coder-utils#101 (accepted gap).
- **Streaming timeout fakes honour `cancel_event`**, so the 5 s
  `thread.join(timeout=5)` in `_ask_agent_stream` returns at once. The 5 s
  join itself is unchanged. The text-stream inactivity test uses a fake clock
  (the module's `time` attribute) instead of a real 2 s sleep.
- **Rule for new tests** added to the "Testing" bullet of
  `docs/architecture/architecture.md`.

Kept as is, on purpose: `tests/test_module_imports.py` (unit tier, the gate's
runtime import check), `tests/cli/test_startup_imports.py`, the warm-up tests
(#1545), the `UNIT` data in `tests/tools/workflow_timing/test_llm_timing.py`.

## Steps

1. Register and wire the two markers; add the test rule to the architecture doc.
2. Crash-logging tier: mark the two subprocess tests, delete the faulthandler
   subprocess test.
3. Streaming timeout tests: fakes honour `cancel_event`; fake clock for the
   text stream.
4. Real toolkit: delete the two real-toolkit unit tests, add the entry-point
   smoke test, run it in the upstream-compat workflow.

## Files created or modified

| File | Step | Change |
|---|---|---|
| `pyproject.toml` | 1 | register the two markers |
| `.github/workflows/ci.yml` | 1 | `unit-tests` excludes, `integration-tests` selects both markers |
| `.claude/CLAUDE.md` | 1 | unit filter (both examples) and "Markers:" list |
| `.run/pytest in tests - just unit tests.run.xml` | 1 | unit filter |
| `tools/get_pytest_performance_stats.bat` | 1 | unit filter |
| `docs/architecture/architecture.md` | 1 | rule for new tests in the "Testing" bullet |
| `tests/utils/test_crash_logging.py` | 2 | two tests marked `crash_logging_integration` |
| `tests/cli/test_main.py` | 2 | delete `test_faulthandler_enabled_on_import` |
| `tests/llm/providers/langchain/test_langchain_streaming_agent.py` | 3 | timeout fakes honour `cancel_event` |
| `tests/llm/providers/langchain/test_langchain_streaming_timeout.py` | 3 | fake clock instead of `time.sleep(2)` |
| `tests/utils/test_toolkit_runner.py` | 4 | delete `test_real_toolkit_test_unattended` |
| `tests/workflow_steps/rebase/test_checks.py` | 4 | delete `test_real_toolkit_failing_test`, unused imports, docstring |
| `tests/utils/test_toolkit_entry_points.py` | 4 | **new** — entry-point smoke test |
| `.github/workflows/upstream-compat-check.yml` | 4 | run the smoke test |

No new folders or modules under `src/`.
