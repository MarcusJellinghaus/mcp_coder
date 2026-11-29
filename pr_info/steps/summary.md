# Summary: Workflow console output at OUTPUT level (#1508)

## Goal

At `--log-level OUTPUT`, a coordinator-run workflow prints a short run log:
one **start line per stage** (named like the stage's commit, #1506), the
outcome lines (checks, CI, label, end line) and the unusual cases that ended
fine. INFO keeps the detail. The logging setup itself is not changed: same
levels, same console sink, no log file. Only messages and their levels change.

Example (`implement`):

```
Rebase result: ok
Tracker: 15 steps, 1 done, 14 open
Implement step 1/15: done in an earlier run
Implement step 2/15: `parseRule` and the per-file coverage gate
…
Implement: final checks
check@standard: ok (20.3 s): …
Implement: CI check
CI_PASSED: Pipeline succeeded (sha: da34b1b)
Successfully updated issue #4 label: status-06:implementing → status-17:code-review-bot
Implement workflow completed successfully! Processed 14 task(s) in 54m 59s.
```

## Architectural / design changes

- **Start lines are the stage index.** Every stage logs
  `<stage label>: <what it does>` at OUTPUT before its work. Labels:
  `Implement`, `Implement step <n>/<total>`, `Plan review[ <run>] round <r>`,
  `Code review[ <run>] round <r>`, `Plan creation[ step <n>/<total>]`,
  `PR creation[ step <n>/<total>]`. Each start line opens a Jenkins console
  section via this pattern (kept in `tests/section_pattern.py`):
  `(^| - OUTPUT - )(Implement( step \d+/\d+)?|(Plan|Code) review( \d+)? round \d+|Plan creation( step \d+/\d+)?|PR creation( step \d+/\d+)?): `
  Outcome and end lines are worded so they do not match: no `: ` directly after
  a label (e.g. `Code review round 2 verdict: 'tasks'`, `Code review: dismissed …`).
- **One source per label.** The commit and the start line use the same code:
  - `implement_label(step)` in `workflows/implement/constants.py` (step commit,
    start lines, tracker commit `Implement: add steps to task tracker`);
  - `ReviewConfig.round_label()` (exists) for review lanes; the label is passed
    into `_after_steps` and `_apply_severity_floor`;
  - `PLAN_CREATION_LABEL` in `workflows/create_plan/core.py`;
  - `PR_CREATION_LABEL` in `workflows/create_pr/helpers.py` (importable by
    `core.py` and `pre_creation.py`).
  No new cross-cutting label module: every user of a label lives inside the
  workflow package that owns it.
- **Shared lines get a level argument, defaulting to INFO.**
  - `_poll_for_ci_completion(..., log_level=logging.INFO)`; `check_and_fix_ci`
    and create-pr phase B pass OUTPUT; auto-merge keeps INFO.
  - `update_workflow_label(..., log_level=logging.INFO)`; `apply_final_label`
    and `handle_workflow_failure` pass OUTPUT; PR-health `_escalate` keeps INFO.
  - `log_progress_summary(project_dir, level=logging.INFO)`; INFO at start,
    DEBUG after each task and at the end.
  - The check loop derives its level from the entry: OUTPUT for
    `implement_final`, INFO for `implement_task`.
- **One tracker scan.** `workflow_utils/task_tracker.py` gets a private
  `_scan_steps(content) -> list[(number, title, done)]` built on
  `STEP_HEADER_PATTERN` (gains a title group). It drives the current-step
  lookup (`get_incomplete_tasks_and_step` now returns `(n, total, title)`) and
  a new `get_step_states(folder)` for the `Tracker:` line and the
  `done in an earlier run` lines. A step is done when it has no unchecked box,
  meta tasks included (the #1506 rule).
- **No duplicates.** A line raised or added at OUTPUT replaces any line saying
  the same (e.g. the workflows' own `✓ Issue label updated` lines go, because
  the shared label line is now at OUTPUT).
- **End lines** only for `implement`, the review lanes, `create-plan`,
  `create-pr` and the coordinator; logged only when the final label update
  succeeded; total duration via the existing `format_elapsed_time` where a
  `start_time` already exists.
- **`ci.py` file size:** `_classify_ci_exception` (pure, 37 lines) moves to a new
  `workflow_steps/ci_errors.py`. The polling functions stay in `ci.py`, so the
  importers `post_creation.py` / `merge.py` and the ~40 test patch strings on
  `mcp_coder.workflow_steps.ci.*` stay valid. No re-export.
- **Coordinator** writes the level resolved by `_resolve_log_level` back onto
  `args` in `cli/main.py`, so dispatched commands get a real level instead of
  `None`.
- **WARNING means an operator should act.** Skipped issues (untrusted body,
  failed trust lookup) and the two untrusted PR-health lines become WARNINGs.
- **`tools/jenkins_watch.py`** recognises the OUTPUT line format (`WARNING: `,
  `ERROR: `, `CRITICAL: `, `WARNING: Reason: `) as well as the INFO format, with
  one optional Timestamper prefix constant `_TS` on every anchored pattern.

## Constraints kept verbatim

- `WORKFLOW FAILED` block (`failure_handling.py`), `REVIEW HANDED OFF` banner and
  its ` - Reason: ` line, `Successfully updated issue #N label:` text.
- The console formatter is not changed; tracebacks stay INFO-only. Generic
  `exc_info` messages get the exception text appended (`…: %s`).
- File-size limit 750 lines: `workflow_steps/ci.py`, `create_plan/core.py`,
  `create_pr/core.py`, `review/core.py` are close. New tests go into new test
  files (`tests/workflow_steps/test_ci.py` is at 744 lines).

## Files

### Created

- `src/mcp_coder/workflow_steps/ci_errors.py` — `_classify_ci_exception`
- `tests/section_pattern.py` — `SECTION_PATTERN` test helper
- `tests/workflow_steps/test_ci_log_levels.py`
- `tests/workflow_utils/test_label_transitions_levels.py`
- `tests/workflow_utils/test_task_tracker_scan.py`
- `tests/workflows/implement/test_output_lines.py`
- `tests/workflows/review/test_output_lines.py`
- `tests/workflows/create_plan/test_output_lines.py`
- `tests/workflows/create_pr/test_output_lines.py`
- `tests/workflows/fix_conflict/test_output_lines.py`
- `tests/workflows/fix_ci/test_output_lines.py`
- `tests/workflow_steps/test_ci_errors.py` (moved from
  `tests/workflow_steps/test_ci_exception_classification.py`, step 1)
- `tests/cli/commands/coordinator/test_commands_output_lines.py`

### Modified

- `src/mcp_coder/workflow_steps/ci.py`, `workflow_steps/rebase.py`
- `src/mcp_coder/workflow_utils/label_transitions.py`, `failure_handling.py`, `task_tracker.py`
- `src/mcp_coder/workflows/implement/constants.py`, `core.py`, `task_processing.py`,
  `task_tracker_prep.py`, `finalisation.py`, `check_loop.py`
- `src/mcp_coder/workflows/review/core.py`, `steps.py`, `severity.py`, `handoff.py`
- `src/mcp_coder/workflows/create_plan/core.py`, `prerequisites.py`
- `src/mcp_coder/workflows/create_pr/core.py`, `helpers.py`, `pre_creation.py`, `post_creation.py`
- `src/mcp_coder/workflows/fix_ci/core.py`, `fix_conflict/core.py`, `rebase_automated.py`
- `src/mcp_coder/workflows/pr_health/checks.py`
- `src/mcp_coder/cli/main.py`, `cli/commands/help.py`,
  `cli/commands/coordinator/commands.py`, `cli/commands/coordinator/core.py`
- `src/mcp_coder/utils/crash_logging.py`, `llm/mlflow_conversation_logger.py`
- `tools/jenkins_watch.py`, `tools/jenkins_status_check.md`
- `docs/cli-reference.md`
- Existing tests asserting changed messages or levels (incl.
  `tests/cli/test_main_coordinator.py`, `tests/workflows/rebase/test_rebase_automated.py`,
  `tests/workflows/pr_health/test_checks.py`,
  mocks of `get_incomplete_tasks_and_step`, `_apply_severity_floor` callers,
  `tests/tools/test_jenkins_watch.py`)

## Steps

1. Move `_classify_ci_exception` to `ci_errors.py` (refactor only)
2. CI result lines: level argument, OUTPUT from `check_and_fix_ci`
3. Label line: level argument, OUTPUT for final and failure labels, duplicates removed
4. Generic `exc_info` messages name the exception
5. Levels note in `help.py` and `docs/cli-reference.md`
6. Tracker scan: step titles and step states
7. `implement`: label helper and start lines
8. `implement`: `Tracker:` line, earlier steps, progress table levels
9. `implement`: check-loop lines
10. `implement`: end line with duration, only on label success
11. Review lanes: round-labelled lines
12. Review lanes: end lines
13. `create-plan`: labelled step lines and end line
14. `create-pr`: labels, start lines, end line on auto-merge
15. `create-pr`: line levels, PR lines, phase B CI at OUTPUT
16. `fix-ci` / `fix-conflict` outcome lines
17. Coordinator: resolved level, dispatch / busy / end lines
18. Coordinator: skipped issues and PR-health lines at WARNING
19. `tools/jenkins_watch.py`: OUTPUT line format

## Checks after every step

Run `mcp__mcp-tools-py__run_format_code`, then
`mcp__mcp-tools-py__run_pylint_check`, `mcp__mcp-tools-py__run_mypy_check` and
`mcp__mcp-tools-py__run_pytest_check` with
`extra_args=["-n", "auto", "-m", "not git_integration and not claude_cli_integration and not copilot_cli_integration and not install_integration and not jenkins_integration and not langchain_integration and not llm_integration and not setup_integration and not textual_integration"]`.
Run `mcp__mcp-workspace__check_file_size` (limit 750) and `mcp__mcp-tools-py__run_lint_imports_check`.
All must pass. Each step is exactly one commit.

## Test conventions

- Capture with `caplog.set_level(OUTPUT)` (`from mcp_coder.utils.log_utils import OUTPUT`)
  and select records with `r.levelno == OUTPUT` (or `>= OUTPUT` when WARNING lines
  belong to the asserted set). Use `r.getMessage()`.
- Start lines: `SECTION_PATTERN.search(msg)` from `tests.section_pattern` must
  match; every other OUTPUT line of the run must not.
