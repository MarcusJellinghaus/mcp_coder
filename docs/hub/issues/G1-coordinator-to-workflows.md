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

The coordinator's dispatch logic lives in `cli/commands/coordinator/`. The hub (presentation, sibling of `cli`) can't import `cli`, so its Launch bot ({{F4}}) can't reuse it. After this issue one call runs a full coordinator cycle from `workflows/coordinator`; `mcp-coder coordinator`, `coordinator test` and `coordinator issue-stats` are thin wrappers in the implement pattern (D-24): `execute_*` resolves args to plain values, makes one call into `workflows/coordinator`, maps the result to an exit code. No behaviour change: same dispatches, same log lines, same exit codes.

## Scope

New package `src/mcp_coder/workflows/coordinator/`. Use `git mv` / `move_symbol` so history follows.

| From `cli/commands/coordinator/` | To `workflows/coordinator/` |
|---|---|
| `core.py` whole: `stage_index`, `_filter_eligible_issues`, `get_eligible_issues`, `DispatchResult`, `dispatch_workflow` | `core.py` |
| `command_templates.py` whole (`core` needs `PRIORITY_ORDER`, `WORKFLOW_TEMPLATES`) | `command_templates.py` |
| `workflow_constants.py` whole (`WORKFLOW_MAPPING`) | `workflow_constants.py` |
| `commands.py`: `_Repo`, `_dispatch_sort_key`, `_SKIPPED_TEMPLATES`, `_log_skipped_issues`, `_log_multiple_status_labels`, `_apply_escalations`, `_collect_work`, `_recheck_after_delay`, the module-level `sleep` import | `cycle.py` |
| `commands.py`: body of `execute_coordinator_run` from "collect work" to the "Finished dispatching" line (sort, per-issue loop, trust gate, `dispatch_workflow`, cache update, `finally: _log_skipped_issues`) | `cycle.py`: new `run_dispatch_cycle(repo_names, jenkins_client, *, force_refresh, log_level, delay, stop=None) -> DispatchCycleResult` |
| `commands.py`: body of `execute_coordinator_test` after arg resolution (`load_repo_config` / validation, `TEST_COMMAND_TEMPLATES`, `start_job`, status poll) | `workflows/coordinator` (module open, see Decisions): e.g. `start_test_job(repo_name, branch_name, jenkins_client, ...) -> TestJobResult` |
| `issue_stats.py`: `validate_issue_labels`, `filter_ignored_issues`, `group_issues_by_category`, `truncate_title`, `format_issue_line`, `display_statistics`, and the body of `execute_coordinator_issue_stats` after `resolve_project_dir` (repo identifier, labels config, `IssueManager.list_issues`, filter, group, display) | `issue_stats.py`: new entry, e.g. `run_issue_stats(project_dir, *, filter_category, show_details) -> int` |

- `DispatchCycleResult`: `started` count, a failed flag for today's two fail-fast `return 1` paths (`STARTED_LABEL_RATE_LIMITED`, dispatch exception), and `dispatches: list[DispatchRecord]` (repo, issue number, workflow, `DispatchResult` or error) — one per attempted dispatch, for the hub's log lines ({{F4}}). Rate limits, `JenkinsError` and `ValueError` propagate as today.
- `stop: threading.Event | None`: checked before each dispatch; the dispatch delay waits through one module-level `_wait(delay, stop)` (`stop.wait(delay)` when given, else `sleep(delay)`), so a set stop ends the cycle without starting another dispatch; a dispatch in progress completes its label write. The CLI passes `None` (no behaviour change). `repo_names` is the repo set the caller wants: `--repo` / `--all` for the CLI, the enabled repos for the hub (D-28).
- Log lines move with the code that writes them (`OUTPUT` level is already used in `workflows`, e.g. `pr_health`). Logger names change from `mcp_coder.cli.commands.coordinator.*` to `mcp_coder.workflows.coordinator.*`.
- `workflows/coordinator/__init__.py` exports the public names (`run_dispatch_cycle`, `DispatchCycleResult`, `DispatchRecord`, `DispatchResult`, `dispatch_workflow`, `get_eligible_issues`, `stage_index`, templates, `WORKFLOW_MAPPING`, `PRIORITY_ORDER`).

**Stays in `cli` — implement pattern (D-24, `cli/commands/implement.py`):** each `execute_*` only resolves args (and config defaults) to plain values, makes one call below `cli`, and maps the result or exception to an exit code. No wiring, loops or GitHub / Jenkins calls of its own.
- `commands.py`: `execute_coordinator_run` (startup log, `create_default_config`, repo list from `--repo` / `--all`, `get_dispatch_delay_seconds`, Jenkins credentials + `JenkinsClient`, call `run_dispatch_cycle`, exception → exit-code mapping); `execute_coordinator_test` (args → `start_test_job`, print via `format_job_output`).
- `issue_stats.py`: only `execute_coordinator_issue_stats(args)` (`resolve_project_dir`, `args.filter`, `args.details` → `run_issue_stats`). It is the last `argparse` user in the file; the moved half must not import `argparse` ({{G0}}'s `argparse_free_logic`, D-25).

**`cli/commands/coordinator/__init__.py`:** exports only the `execute_*` handlers and `format_job_output`. Drop the re-exported constants and business logic; callers import from `workflows.coordinator`.

**Architecture config:** none. {{G0}} lets `mcp_coder.workflows` depend on `mcp_coder.jenkins_operations` in `tach.toml` (`core.py` uses `JenkinsClient`, `job_url_path`, `build_jenkins_label`, `find_waiting_build`); `layered_architecture` already puts `workflows` above `jenkins_operations` and below `cli`. G1 creates `workflows/coordinator/` itself; both tools count it as part of `mcp_coder.workflows`.

**Tests** (move with `move_file`; keep test names):
- To `tests/workflows/coordinator/`: `test_core_dispatch.py`, `test_core_eligibility.py`, `test_command_templates.py`, `test_command_templates_setup.py`, `test_command_templates_windows_cmd.py`, `test_issue_stats.py` (pure helpers). `test_issue_stats_cli.py` stays; its `ISSUE_STATS` patch target splits into CLI and workflow modules (`get_repository_identifier`, `load_labels_config`, `IssueManager`, `display_statistics` move). Retarget imports and `patch("…coordinator.core.X")` strings; `test_command_templates.py` reads `inspect.getsource(command_templates)` — new import path.
- Stay in `tests/cli/commands/coordinator/` (they drive `execute_coordinator_run`): `test_commands.py`, `test_commands_capacity_gate.py`, `test_commands_dispatch_order.py`, `test_commands_output_lines.py`, `test_commands_pr_health.py`, `test_commands_trust_gate.py`, `test_integration.py`. Retarget every patch of a name that moved to `cycle.py`; tests of private helpers (`_collect_work`, `_recheck_after_delay`, `_Repo`) may move to `tests/workflows/coordinator/`.
- `tests/cli/commands/coordinator/conftest.py`: retarget `_trusted_issue_bodies` (`evaluate_body_trust`), `_no_dispatch_sleep` (`sleep`), `_no_pr_health` (`check_pr_health`) to `workflows.coordinator.cycle`; `_dispatch_delay` stays on `commands`. Tests moved to `tests/workflows/coordinator/` need the same autouse fixtures in a new `tests/workflows/coordinator/conftest.py` (`test_module_independence` forbids importing from `tests.cli`).
- `caplog.set_level(..., logger="mcp_coder.cli.commands.coordinator[.core|.commands]")` and `COMMANDS_LOGGER` constants → new logger names.
- `vulture_whitelist.py`: update the comments that name `workflow_constants.py` and the coordinator conftest; add entries for fixtures in the new conftest.

**Docs:** `docs/configuration/config.md` (path of `DEFAULT_TEST_COMMAND`), `docs/architecture/architecture.md` (add `coordinator` to the `workflows` row).

**Risks:**
- *Silent no-op patches.* Any name `commands.py` still imports after the move (e.g. `load_config` for the repo list) keeps `patch("…commands.X")` working without reaching the moved code: a run test would read the real user config. Retarget every patch that steers `_collect_work` / `start_test_job` to the workflow module explicitly. Patches of names `commands.py` drops fail loudly with `AttributeError`.
- `_recheck_after_delay` relies on a module-level `sleep` name so tests patch it in one place; keep one patch point in `cycle.py` (`_wait`), and retarget `_no_dispatch_sleep` to it.

**Shared files with {{G2}} (parallel work):** G1 owns `__init__.py`, `core.py`, `commands.py`, `command_templates.py`, `workflow_constants.py`, `issue_stats.py` in `cli/commands/coordinator/` and the `test_commands*`, `test_core_*`, `test_command_templates*`, `test_issue_stats*`, `test_integration` tests. G2 owns `commands_vscodeclaude.py` and the `test_vscodeclaude_*` tests. Both edit `tests/cli/commands/coordinator/conftest.py` (G1: the four coordinator fixtures; G2: `_no_untrusted_launch_keys` only) and `vulture_whitelist.py` — separate hunks; the second to merge rebases.

## Requirements covered

- R-63 (prerequisite): the hub's Launch bot runs the same cycle as `mcp-coder coordinator`.
- N-03: decision logic UI-free and unit-tested.

## Out of scope

- Dispatch lock around the cycle → {{F4}}.
- vscodeclaude orchestration and `commands_vscodeclaude.py` → {{G2}}.
- Changes to `check_pr_health` → {{G3}} (G1 only moves its call site; the signature stays).

## Acceptance criteria

- [ ] `workflows/coordinator/` holds eligibility, dispatch, templates, `WORKFLOW_MAPPING` and `run_dispatch_cycle`; `cli/commands/coordinator/` keeps only `commands.py`, `commands_vscodeclaude.py`, `issue_stats.py`, `__init__.py`.
- [ ] `commands.py` imports no `IssueManager`, `get_all_cached_issues`, `dispatch_workflow`, `evaluate_body_trust` or `check_pr_health`.
- [ ] `run_dispatch_cycle` takes no `argparse.Namespace`; nothing under `workflows/coordinator/` imports `argparse` ({{G0}}'s `argparse_free_logic` passes).
- [ ] `DispatchCycleResult.dispatches` lists every attempted dispatch with its outcome; a set `stop` event starts no further dispatch (unit tests with a fake client).
- [ ] `execute_coordinator_run`, `execute_coordinator_test` and `execute_coordinator_issue_stats` each resolve args and make one call into `workflows/coordinator`; none calls GitHub or Jenkins APIs itself or loops over issues (D-24).
- [ ] `mcp-coder coordinator test` and `coordinator issue-stats` print the same output with the same exit codes.
- [ ] Same output lines in the same order and same exit codes for `mcp-coder coordinator` (existing CLI tests pass with retargeted patches only, no assertion changes).
- [ ] No test patches a name in `cli.commands.coordinator.commands` that the moved code no longer reads from there (Risks under Scope).
- [ ] tach, lint-imports, pylint, mypy, pytest, vulture pass.

## Decisions

- D-91 (first step: move orchestration out of `cli`), D-94 (call, don't rewrite), D-24 (thin CLI, implement pattern), D-25 (`argparse` contract).
- Module for `start_test_job` (`cycle.py`, `core.py` or a new `test_job.py`) — settle in analysis.
- No compatibility re-exports in `cli/commands/coordinator/__init__.py`; settle in analysis if a caller outside tests needs them (none found).
- Exact split of `cycle.py` (one module vs. `collect.py` + `cycle.py`) — settle in analysis against the 600-line limit.

## Dependencies / references

- Read first: docs/hub/requirements.md, docs/hub/architecture.md (§2 Where things go, §4 Launch toggles, §10 Risks).
- Epic {{EPIC}}; depends on {{G0}} (tach line); blocks {{F2}} (`WORKFLOW_MAPPING` outside `cli`), {{F4}}.
