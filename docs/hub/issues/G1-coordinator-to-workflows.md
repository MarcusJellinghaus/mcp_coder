<!--
title: Move coordinator logic from cli into workflows/coordinator
repo: MarcusJellinghaus/mcp_coder
labels: [refactor, Coordinate, Workflows]
step: G1
depends_on: [G0]
blocks: [F2, F4]
-->

**Blocked by** {{G0}}. Part of epic {{EPIC}} (step G1).

## Purpose

The coordinator's dispatch logic lives in `cli/commands/coordinator/`. The hub (presentation, sibling of `cli`) can't import `cli`, so its Launch bot ({{F4}}) can't reuse it. After this issue one call runs a full coordinator cycle from `workflows/coordinator`; `mcp-coder coordinator` and `coordinator test` are thin wrappers. No behaviour change: same dispatches, same log lines, same exit codes.

## Scope

New package `src/mcp_coder/workflows/coordinator/`. Use `git mv` / `move_symbol` so history follows.

| From `cli/commands/coordinator/` | To `workflows/coordinator/` |
|---|---|
| `core.py` whole: `stage_index`, `_filter_eligible_issues`, `get_eligible_issues`, `DispatchResult`, `dispatch_workflow` | `core.py` |
| `command_templates.py` whole (`core` needs `PRIORITY_ORDER`, `WORKFLOW_TEMPLATES`) | `command_templates.py` |
| `workflow_constants.py` whole (`WORKFLOW_MAPPING`) | `workflow_constants.py` |
| `commands.py`: `_Repo`, `_dispatch_sort_key`, `_SKIPPED_TEMPLATES`, `_log_skipped_issues`, `_log_multiple_status_labels`, `_apply_escalations`, `_collect_work`, `_recheck_after_delay`, the module-level `sleep` import | `cycle.py` |
| `commands.py`: body of `execute_coordinator_run` from "collect work" to the "Finished dispatching" line (sort, per-issue loop, trust gate, `dispatch_workflow`, cache update, `finally: _log_skipped_issues`) | `cycle.py`: new `run_dispatch_cycle(repo_names, jenkins_client, *, force_refresh, log_level, delay) -> DispatchCycleResult` |

- `DispatchCycleResult`: `started` count plus a failed flag for today's two fail-fast `return 1` paths (`STARTED_LABEL_RATE_LIMITED`, dispatch exception). Rate limits, `JenkinsError` and `ValueError` propagate as today.
- Log lines move with the code that writes them (`OUTPUT` level is already used in `workflows`, e.g. `pr_health`). Logger names change from `mcp_coder.cli.commands.coordinator.*` to `mcp_coder.workflows.coordinator.*`.
- `workflows/coordinator/__init__.py` exports the public names (`run_dispatch_cycle`, `DispatchCycleResult`, `DispatchResult`, `dispatch_workflow`, `get_eligible_issues`, `stage_index`, templates, `WORKFLOW_MAPPING`, `PRIORITY_ORDER`).

**Stays in `cli/commands/coordinator/commands.py`:** `execute_coordinator_run` (startup log, `create_default_config`, repo list from `--repo` / `--all`, `get_dispatch_delay_seconds`, Jenkins credentials + `JenkinsClient`, call `run_dispatch_cycle`, exception → exit-code mapping), `execute_coordinator_test`, `format_job_output`. `issue_stats.py` is untouched.

**`cli/commands/coordinator/__init__.py`:** exports only the `execute_*` handlers and `format_job_output`. Drop the re-exported constants and business logic; callers import from `workflows.coordinator`.

**Architecture config:** none. {{G0}} lets `mcp_coder.workflows` depend on `mcp_coder.jenkins_operations` in `tach.toml` (`core.py` uses `JenkinsClient`, `job_url_path`, `build_jenkins_label`, `find_waiting_build`); `layered_architecture` already puts `workflows` above `jenkins_operations` and below `cli`. G1 creates `workflows/coordinator/` itself; both tools count it as part of `mcp_coder.workflows`.

**Tests** (move with `move_file`; keep test names):
- To `tests/workflows/coordinator/`: `test_core_dispatch.py`, `test_core_eligibility.py`, `test_command_templates.py`, `test_command_templates_setup.py`, `test_command_templates_windows_cmd.py`. Retarget imports and `patch("…coordinator.core.X")` strings; `test_command_templates.py` reads `inspect.getsource(command_templates)` — new import path.
- Stay in `tests/cli/commands/coordinator/` (they drive `execute_coordinator_run`): `test_commands.py`, `test_commands_capacity_gate.py`, `test_commands_dispatch_order.py`, `test_commands_output_lines.py`, `test_commands_pr_health.py`, `test_commands_trust_gate.py`, `test_integration.py`. Retarget every patch of a name that moved to `cycle.py`; tests of private helpers (`_collect_work`, `_recheck_after_delay`, `_Repo`) may move to `tests/workflows/coordinator/`.
- `tests/cli/commands/coordinator/conftest.py`: retarget `_trusted_issue_bodies` (`evaluate_body_trust`), `_no_dispatch_sleep` (`sleep`), `_no_pr_health` (`check_pr_health`) to `workflows.coordinator.cycle`; `_dispatch_delay` stays on `commands`. Tests moved to `tests/workflows/coordinator/` need the same autouse fixtures in a new `tests/workflows/coordinator/conftest.py` (`test_module_independence` forbids importing from `tests.cli`).
- `caplog.set_level(..., logger="mcp_coder.cli.commands.coordinator[.core|.commands]")` and `COMMANDS_LOGGER` constants → new logger names.
- `vulture_whitelist.py`: update the comments that name `workflow_constants.py` and the coordinator conftest; add entries for fixtures in the new conftest.

**Docs:** `docs/configuration/config.md` (path of `DEFAULT_TEST_COMMAND`), `docs/architecture/architecture.md` (add `coordinator` to the `workflows` row).

**Risks:**
- *Silent no-op patches.* `commands.py` still imports `load_repo_config` and `validate_repo_config` for `execute_coordinator_test`, so `patch("…commands.load_repo_config")` keeps working but no longer reaches `_collect_work`: a run test would read the real user config. Retarget these to `cycle` explicitly. Patches of names `commands.py` drops fail loudly with `AttributeError`.
- `_recheck_after_delay` relies on a module-level `sleep` name so tests patch it in one place; keep that in `cycle.py`.

**Shared files with {{G2}} (parallel work):** G1 owns `__init__.py`, `core.py`, `commands.py`, `command_templates.py`, `workflow_constants.py` in `cli/commands/coordinator/` and the `test_commands*`, `test_core_*`, `test_command_templates*`, `test_integration` tests. G2 owns `commands_vscodeclaude.py` and the `test_vscodeclaude_*` tests. Both edit `tests/cli/commands/coordinator/conftest.py` (G1: the four coordinator fixtures; G2: `_no_untrusted_launch_keys` only) and `vulture_whitelist.py` — separate hunks; the second to merge rebases.

## Requirements covered

- R-63 (prerequisite): the hub's Launch bot runs the same cycle as `mcp-coder coordinator`.
- N-03: decision logic UI-free and unit-tested.

## Out of scope

- Dispatch lock around the cycle → {{F4}}.
- vscodeclaude orchestration and `commands_vscodeclaude.py` → {{G2}}.
- Changes to `check_pr_health` → {{G3}} (G1 only moves its call site; the signature stays).
- `issue_stats.py`.

## Acceptance criteria

- [ ] `workflows/coordinator/` holds eligibility, dispatch, templates, `WORKFLOW_MAPPING` and `run_dispatch_cycle`; `cli/commands/coordinator/` keeps only `commands.py`, `commands_vscodeclaude.py`, `issue_stats.py`, `__init__.py`.
- [ ] `commands.py` imports no `IssueManager`, `get_all_cached_issues`, `dispatch_workflow`, `evaluate_body_trust` or `check_pr_health`.
- [ ] `run_dispatch_cycle` takes no `argparse.Namespace`.
- [ ] Same output lines in the same order and same exit codes for `mcp-coder coordinator` (existing CLI tests pass with retargeted patches only, no assertion changes).
- [ ] No test patches a name in `cli.commands.coordinator.commands` that the moved code no longer reads from there (Risks under Scope).
- [ ] tach, lint-imports, pylint, mypy, pytest, vulture pass.

## Decisions

- D-91 (first step: move orchestration out of `cli`), D-94 (call, don't rewrite).
- No compatibility re-exports in `cli/commands/coordinator/__init__.py`; settle in analysis if a caller outside tests needs them (none found).
- Exact split of `cycle.py` (one module vs. `collect.py` + `cycle.py`) — settle in analysis against the 600-line limit.

## Dependencies / references

- Read first: docs/hub/requirements.md, docs/hub/architecture.md (§2 Where things go, §4 Launch toggles, §10 Risks).
- Epic {{EPIC}}; depends on {{G0}} (tach line); blocks {{F2}} (`WORKFLOW_MAPPING` outside `cli`), {{F4}}.
