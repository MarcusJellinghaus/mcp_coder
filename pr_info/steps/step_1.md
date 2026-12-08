# Step 1 — Pytest rule and unit-filter copies (docs/config only)

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md`.
> Docs and config only: no Python code changes, so no new tests. Replace the
> pytest parts of `.claude/CLAUDE.md` "Code quality checks", update the
> architecture doc bullet and the two copies of the unit filter, exactly as
> described. Finish with one commit.

## Precondition

`.claude/CLAUDE.md` "Code quality checks" contains the **Pylint:** paragraph
(from #1650) and the line starting `**Pytest:** always use`. If either is
missing, write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- `.claude/CLAUDE.md` — section "## Code quality checks"
- `docs/architecture/architecture.md` — "**Quality gates.**" bullet (line ~151)
- `.run/pytest in tests - just unit tests.run.xml` — `_new_additionalArguments`
- `tools/get_pytest_performance_stats.bat` — the `[1/3] UNIT TESTS` `pytest -m "..."` line (~62)

## WHAT

### 1. `.claude/CLAUDE.md`

Keep unchanged: the three-tool block, "All checks must pass before
proceeding.", **Pylint:**, **Ruff:**. Replace everything from the line
`**Pytest:** always use ...` up to (not including) `## Scratch probes` with:

````markdown
**Pytest:** while working, run only the tests of the modules you changed: relative test-file paths in `extra_args`, plus the unit filter (an absolute path is ignored and the whole suite runs; a path without the filter also runs that file's integration tests). Run the full unit suite once, before you finish — in an implement step, before completing the step, with its "Quality checks" sub-task. If that run fails, fix and re-run only the failed tests and the changed modules' tests, not the full suite again. Misses are caught later: in implement steps by the `implement_final` gate, elsewhere by CI.

If a changed module's tests carry an integration marker, run them with that marker only when they need nothing but local tools (e.g. `git_integration`). Run integration groups that call external services (Claude CLI, Copilot, Jenkins, LLM providers, GitHub) only when the change is about them or the issue asks.

The unit filter excludes every marker ending in `integration`, as the `implement_final` gate's `test@quick` does. Pass it via `markers=`; don't also pass `-m` in `extra_args` (it is dropped). `-n auto` and `--tb=short` are already in `addopts`.

```python
# Targeted: tests of the changed modules (relative paths)
mcp__mcp-tools-py__run_pytest_check(markers=["not git_integration and not claude_cli_integration and not copilot_cli_integration and not install_integration and not jenkins_integration and not langchain_integration and not llm_integration and not mlflow_integration and not setup_integration and not textual_integration and not hub_probe_integration and not hub_ui_integration and not integration"], extra_args=["tests/utils/test_toolkit_runner.py"])

# Full unit suite (once, before you finish)
mcp__mcp-tools-py__run_pytest_check(markers=["not git_integration and not claude_cli_integration and not copilot_cli_integration and not install_integration and not jenkins_integration and not langchain_integration and not llm_integration and not mlflow_integration and not setup_integration and not textual_integration and not hub_probe_integration and not hub_ui_integration and not integration"])

# Specific integration tests
mcp__mcp-tools-py__run_pytest_check(markers=["git_integration"])
```

Markers: `git_integration`, `claude_cli_integration`, `copilot_cli_integration`, `install_integration`, `jenkins_integration`, `langchain_integration`, `llm_integration`, `mlflow_integration`, `setup_integration`, `textual_integration`, `hub_probe_integration`, `hub_ui_integration`, `integration`.

When debugging test failures, add `"-v", "-s"` to extra_args.
````

### 2. `docs/architecture/architecture.md`

Replace the first sentence of the "**Quality gates.**" bullet:

- old: `mypy, ruff and pytest must pass after every change, run through the MCP tools.`
- new: `mypy, ruff and pytest must pass after every change, run through the MCP tools (the changed modules' tests while working, the full unit suite once before finishing).`

Leave the rest of the bullet (pylint sentence, CI matrix, link) unchanged.

### 3. Filter copies

In both files replace only the `-m` expression with the unit filter from
`summary.md` (13 markers). Keep every other flag: the XML keeps
`-n auto --durations=20` and its `\&quot;` quoting; the `.bat` keeps
`--durations=20 -n0 -q --tb=no --no-header -p no:warnings` (`-n0` is
deliberate). Do not touch `.github/workflows/ci.yml`.

## ALGORITHM

None (text edits).

## DATA

None.

## Checks

- `search_files` for `not hub_ui_integration"` / `not hub_ui_integration\&quot;`:
  no hit left in `.claude/CLAUDE.md`, the `.run` XML or the `.bat` (only `ci.yml` may still have the old set).
- `search_files` for `and not mlflow_integration and not setup_integration`: hits in CLAUDE.md (2), the XML and the `.bat`.
- No Python changed: mypy/ruff/pytest not required for this step.

## Commit

`docs: pytest rule — targeted tests while working, full unit suite once`
(paths: the four files above).
