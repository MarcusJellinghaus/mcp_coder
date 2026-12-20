# Step 1 — Register and wire the markers `toolkit_integration` and `crash_logging_integration`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md`.
> Register the two new pytest markers, wire them into every unit filter and
> into CI, and add the rule for new tests to the architecture doc. No test
> uses the markers yet; steps 2 and 4 apply them. One commit.

## WHERE / WHAT

No Python code; configuration and docs only. TDD does not apply (no
behaviour to test); the existing suite must stay green, and `--strict-markers`
accepts the new names from now on.

1. **`pyproject.toml`** — `[tool.pytest.ini_options].markers`, after
   `hub_ui_integration`, add:
   ```toml
   "toolkit_integration: tests that load and run the real toolkit through the mcp_coder.toolkits entry points (needs current entry-point metadata of mcp_coder and mcp-tools-py)",
   "crash_logging_integration: tests that start a real Python subprocess to check crash-log writing and cleanup",
   ```
2. **`.github/workflows/ci.yml`**
   - `unit-tests` job, "Run unit-tests" `-m` expression: append
     `and not toolkit_integration and not crash_logging_integration`.
   - `integration-tests` job, "Run integration-tests" `-m` expression: append
     `or toolkit_integration or crash_logging_integration`.
   - Do not touch other filters (`jenkins_integration` / `mlflow_integration`
     gaps belong to #1950).
3. **`.claude/CLAUDE.md`**
   - Both `markers=[...]` examples (targeted and full unit suite): append
     `and not toolkit_integration and not crash_logging_integration` after
     `not hub_ui_integration`.
   - "Markers:" list: append `` `toolkit_integration`, `crash_logging_integration` ``.
4. **`.run/pytest in tests - just unit tests.run.xml`** — in the `-m` value,
   insert ` and not toolkit_integration and not crash_logging_integration`
   right after `not hub_ui_integration` (before the escaped closing quote
   `\&quot;`).
5. **`tools/get_pytest_performance_stats.bat`** — the unit-test `pytest -m "..."`
   line: append the same two `and not ...` terms.
6. **`docs/architecture/architecture.md`** — extend the "**Testing.**" bullet
   with one or two sentences:
   > The unit tier stays in-process, with fakes at every boundary. A test that
   > starts a real process or uses another repo's real code gets a
   > `<boundary>_integration` marker. Exception: fresh-interpreter
   > import/startup guards (`tests/test_module_imports.py`,
   > `tests/cli/test_startup_imports.py`) stay in the unit tier.

Leave `tests/tools/workflow_timing/test_llm_timing.py` (`UNIT` data) alone.

## ALGORITHM

None.

## DATA

Final unit filter (identical in CLAUDE.md, `.run` XML and `.bat`):

```
not git_integration and not claude_cli_integration and not copilot_cli_integration and not install_integration and not jenkins_integration and not langchain_integration and not llm_integration and not mlflow_integration and not setup_integration and not textual_integration and not hub_probe_integration and not hub_ui_integration and not toolkit_integration and not crash_logging_integration
```

## Done when

- Both markers are registered and appear in all five filter locations and in
  both CI jobs as described.
- The architecture doc carries the rule.
- Project checks pass.
