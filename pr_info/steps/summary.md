# Summary — #1563 Move coordinator logic from `cli` into `workflows/coordinator`

Part of epic #1561 (step G1). Blocked by #1562 (merged: `argparse_free_logic` contract in `.importlinter`, `workflows → jenkins_operations / mcp_workspace` in `tach.toml`).

Read first: `.claude/knowledge_base/refactoring_principles.md` (move, don't change; allowed edits; verify).

## Goal

The coordinator's dispatch logic lives in `cli/commands/coordinator/`. The hub (a sibling of `cli`) can't import `cli`, so its Launch bot (#1575) can't reuse it. After this PR:

- One call, `workflows.coordinator.cycle.run_dispatch_cycle(...)`, runs a full coordinator cycle.
- `mcp-coder coordinator`, `mcp-coder coordinator --dry-run --repo X --branch-name Y` and `mcp-coder gh-tool issue-stats` are thin wrappers (implement pattern, D-24). Each `execute_*` resolves its args to plain values, makes one call into `workflows/coordinator` and maps the result or exception to an exit code.
- No behaviour change: the same dispatches, cache updates, OUTPUT lines and exit codes. Only logger names change (`mcp_coder.cli.commands.coordinator.*` → `mcp_coder.workflows.coordinator.*`).
- The last step adds the hub's cycle API (`records`, `stop`), unused by the CLI.

## Architectural / design changes

| Before | After |
|---|---|
| Eligibility, dispatch, templates and `WORKFLOW_MAPPING` in `cli/commands/coordinator/` | In `workflows/coordinator/` (application layer). Callable from `cli` and later from the hub. |
| `execute_coordinator_run` collects the work, sorts it, runs the trust gate and dispatch, and updates the cache | `workflows/coordinator/cycle.py::run_dispatch_cycle` does all of it. The CLI only resolves the config, the repo list, the delay and the Jenkins client, calls once, and prints "Finished dispatching …". |
| `execute_coordinator_test` loads the repo config, starts the Jenkins job and polls its status | `workflows/coordinator/dry_run.py::start_test_job`. The CLI formats the result with `format_job_output`. |
| `issue_stats.py` (cli) holds helpers and logic | Helpers and `run_issue_stats` in `workflows/coordinator/issue_stats.py`. The cli file keeps only `execute_coordinator_issue_stats`. |
| `cli/commands/coordinator/__init__.py` re-exports constants and business logic | Exports only `execute_coordinator_run`, `execute_coordinator_test`, the two vscodeclaude handlers and `format_job_output`. Callers import from `workflows.coordinator`. |
| `DUPLICATE_PROTECTION_SECONDS` in `constants.py`, re-exported by `workflow_constants.py` | Dropped (no reader). |

- **Fail-fast paths:** the two `return 1` paths inside the dispatch loop become `DispatchCycleResult(started, failed=True)`. Every exception propagates exactly as today, and the CLI's `except` blocks map them to exit codes unchanged.
- **Layering:** `workflows.coordinator` never imports `argparse` (contract `argparse_free_logic`) and never imports `cli`. No change to `.importlinter` or `tach.toml`.
- **Hub API (last step):**
  - `run_dispatch_cycle(..., stop=None, records=None)`.
  - `records` is a sink of `DispatchRecord(kind, repo, issue, result)`, appended right after `dispatch_workflow` returns.
  - `stop` is a `threading.Event`, checked at the top of each loop iteration, inside `_recheck_after_delay` right after `_wait`, and in the loop right after `_recheck_after_delay`. It sets `DispatchCycleResult.stopped`.
  - Sleeping goes through `_wait(delay, stop) -> bool`. The patch point stays `cycle.sleep`.

## Public API of `mcp_coder.workflows.coordinator` (`__init__.py`)

- From `cycle`: `run_dispatch_cycle`, `DispatchCycleResult`, `DispatchRecord` (the last from step 5 on).
- From `core`: `DispatchResult`, `dispatch_workflow`, `get_eligible_issues`, `stage_index`.
- From `workflow_constants`: `WORKFLOW_MAPPING`.
- From `command_templates`: all templates that the cli `__init__.py` exports today (`DEFAULT_TEST_COMMAND`, `DEFAULT_TEST_COMMAND_WINDOWS`, `*_COMMAND_TEMPLATE`, `*_COMMAND_WINDOWS`, `TEST_COMMAND_TEMPLATES`, `WORKFLOW_TEMPLATES`, `PRIORITY_ORDER`).
- Not exported from the package: `start_test_job` and `run_issue_stats`. The CLI imports them from their submodules, as `implement.py` does with `workflows.implement.core`.

## Files and folders

**Created**
- `src/mcp_coder/workflows/coordinator/__init__.py`
- `src/mcp_coder/workflows/coordinator/command_templates.py` (moved)
- `src/mcp_coder/workflows/coordinator/workflow_constants.py` (moved)
- `src/mcp_coder/workflows/coordinator/core.py` (moved)
- `src/mcp_coder/workflows/coordinator/issue_stats.py` (helpers moved + `run_issue_stats`)
- `src/mcp_coder/workflows/coordinator/dry_run.py` (`start_test_job`, `DryRunJob`)
- `src/mcp_coder/workflows/coordinator/cycle.py` (helpers moved + `run_dispatch_cycle`, `DispatchCycleResult`, later `DispatchRecord`, `_wait`)
- `tests/workflows/coordinator/__init__.py`
- `tests/workflows/coordinator/test_core_dispatch.py`, `test_core_eligibility.py`, `test_command_templates.py`, `test_command_templates_setup.py`, `test_command_templates_windows_cmd.py`, `test_issue_stats.py` (moved with `move_file`)
- `tests/workflows/coordinator/conftest.py`, `tests/workflows/coordinator/test_cycle.py` (step 5)

**Modified**
- `src/mcp_coder/cli/commands/coordinator/__init__.py`, `commands.py`, `issue_stats.py`
- `src/mcp_coder/constants.py` (drop `DUPLICATE_PROTECTION_SECONDS`)
- `tests/cli/commands/coordinator/conftest.py`, `test_commands.py`, `test_commands_capacity_gate.py`, `test_commands_dispatch_order.py`, `test_commands_output_lines.py`, `test_commands_pr_health.py`, `test_commands_trust_gate.py`, `test_integration.py`, `test_issue_stats_cli.py`
- `docs/configuration/config.md` (path of `DEFAULT_TEST_COMMAND`), `docs/architecture/architecture.md` (add `coordinator` to the `workflows` row)
- `vulture_whitelist.py` only if vulture flags a new test fixture (step 5 reuses existing fixture names, so normally no edit)

**Deleted (moved away)**
- `src/mcp_coder/cli/commands/coordinator/command_templates.py`, `workflow_constants.py`, `core.py`
- The moved test files under `tests/cli/commands/coordinator/`

After step 4, `cli/commands/coordinator/` holds only `__init__.py`, `commands.py`, `commands_vscodeclaude.py` and `issue_stats.py`.

## Steps

The issue's plan step 1 (pure move and extraction) is split into four independent commits. Each leaves the code working with all tests green. The issue's plan step 2 is step 5 here.

1. `step_1.md`: move `command_templates.py`, `workflow_constants.py` and `core.py` (and their tests); drop `DUPLICATE_PROTECTION_SECONDS`; slim the cli `__init__.py`; update the docs.
2. `step_2.md`: split `issue_stats.py` and add `run_issue_stats`.
3. `step_3.md`: `dry_run.py::start_test_job`; thin `execute_coordinator_test`.
4. `step_4.md`: `cycle.py::run_dispatch_cycle`; thin `execute_coordinator_run`; retarget the cli conftest fixtures.
5. `step_5.md`: cycle API for the hub (`records`, `stop`, `_wait`, `stopped`) with unit tests (TDD).

## Rules for every step

- Move with `mcp__mcp-tools-py__move_module` / `move_symbol` (src) and `mcp__mcp-workspace__move_file` (tests), not `git mv`. Hand edits only as listed in the refactoring principles and in the step.
- Steps 1–4 are pure moves. Tests change only in imports, patch target strings and logger names; no assertion changes, and test names are kept. Steps 1–4 are not TDD: retargeting is the "test" half.
- No name starting with `Test` in `src`. No `.dispatch(` call syntax in new `src` code. Nothing under `workflows/coordinator/` imports `argparse` or `cli`.
- Watch for silent no-ops:
  - Patches on names `commands.py` still imports (`JenkinsClient`, `get_jenkins_credentials`, `create_default_config`, `load_config`) replace nothing in the moved code.
  - Logger filters on the old logger pass vacuously for lines the moved code writes.
- If a precondition fails (a refactoring tool errors, an existing test needs an assertion change, a check can't be made green within the allowed edits), write one line to `pr_info/.blocked.txt` and stop.
- Checks per step: `run_format_code`, `run_pylint_check`, `run_mypy_check`, `run_pytest_check` (`-n auto`, with the unit-test marker exclusion from CLAUDE.md), `run_ruff_check`, `run_vulture_check`, `run_lint_imports_check`, `run_tach_check`, `check_file_size` (750). Compare the test count with the count before the step; it must be unchanged in steps 1–4.
