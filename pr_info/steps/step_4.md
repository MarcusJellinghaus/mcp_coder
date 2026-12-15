# Step 4: Switch `core.py` to the script and `run_workflow`; migrate tests; contract and docs

See `pr_info/steps/summary.md` for the target script, the entry point and the accepted
deviations. This step makes `core.py` the business rules only, deletes implement's own
failure path and moves every test onto the runtime's failure path.

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_4.md`).
> Rewrite `src/mcp_coder/workflows/implement/core.py` as the script `implement(run)` plus the
> entry point `run_implement_workflow`, exactly as shown in the summary, using the steps from
> `steps.py` (step 3) and `IMPLEMENT` / `ImplementResult` from `definition.py` (step 2).
> Delete `failure_reporting.py` and `tests/workflows/implement/test_failure_reporting.py`
> (moving its remaining tests), migrate the implement tests to the new patch targets listed
> below, add `mcp_coder.workflows.implement.core` to the `workflow_scripts` import contract, and
> update the docs and `vulture_whitelist.py`. Behaviour stays identical except the deviations
> listed in the summary. Remove both `noqa: C901` comments from `core.py`.

## WHERE

- `src/mcp_coder/workflows/implement/core.py` (rewrite)
- Delete `src/mcp_coder/workflows/implement/failure_reporting.py`
- `src/mcp_coder/workflows/implement/task_tracker_prep.py` (`TrackerPrepError` docstring:
  "Failure reason of the workflow abort" instead of "passed to the workflow's `fail`")
- `src/mcp_coder/workflows/review/handoff.py:124` (comment "Mirrors `implement/core.py`" →
  name the runtime / implement definition)
- `.importlinter` (`workflow_scripts.source_modules` += `mcp_coder.workflows.implement.core`)
- `docs/architecture/workflows.md` (remove the `implement:` "Known gaps" bullet; change
  "Different end lines: `implement`, `fix_conflict`" to `fix_conflict` only)
- `docs/hub/data-inventory/repo.md` (cite `implement/definition.py` for `get_repo_flag`)
- `vulture_whitelist.py` (`_stub_head_sha` comment → steps' `get_latest_commit_sha`;
  `_.caught_exception` comment no longer names implement's closure; drop `_.mock_step_progress`
  / `_.mock_finalisation` if the tests no longer have those parameters)
- Tests in `tests/workflows/implement/`: `conftest.py`, `test_core.py`, `test_core_auth.py`,
  `test_core_check_abort.py`, `test_core_failure_categories.py`, `test_core_failure_routing.py`,
  `test_core_final_check.py`, `test_core_rebase.py`, `test_core_safety_net.py`,
  `test_core_sigterm.py`, `test_core_workflow.py`, `test_output_lines.py`, `test_phase_lines.py`;
  delete `test_failure_reporting.py`

## WHAT

```python
def implement(run: RunContext) -> ImplementResult:          # the script, see summary
def run_implement_workflow(project_dir: Path, provider: str, mcp_config: str | None = None,
                           settings_file: str | None = None, update_issue_labels: bool = False,
                           post_issue_comments: bool = False) -> int:   # signature unchanged
```

## HOW

- `core.py` imports only: `logging`, `time`, `Path`, `RunContext`, `run_workflow`
  (`workflow_utils.runtime`), `WorkflowAbort` (`workflow_utils.failure_handling`),
  `.definition` (`IMPLEMENT`, `ImplementResult`), `.steps`. No `llm.*`, `mcp_workspace_git`,
  `repo_config`, `failure_reporting` imports remain.
- The script has no `try`, logs nothing, and returns `ImplementResult` (never a bare `int`).
- Entry point keeps `logger.info(f"Starting implement workflow for project: {project_dir}")` first,
  then reads `time.time()` once into the `RunContext` before the prerequisites.

## ALGORITHM (entry point)

```
logger.info("Starting implement workflow for project: ...")
run = RunContext(project_dir, None, provider, mcp_config, settings_file,
                 update_issue_labels, post_issue_comments, time.time(), IMPLEMENT)
if not prerequisites_ok(run): return 1
rebase_onto_parent(run)
return run_workflow(run, implement)
```

## DATA

- Exit codes unchanged: 1 on prerequisites / abort / crash, label rc on a failed success label, else 0.
- Success label: runtime calls `apply_final_label(project_dir, "implementing", "code_review"|"code_review_bot")`
  with three positional arguments (no issue number).

## Test migration

Patch-target mapping (`_CORE = "mcp_coder.workflows.implement.core"`,
`_STEPS = "mcp_coder.workflows.implement.steps"`):

| Old target | New target |
|---|---|
| `core.<helper>` (`check_git_clean`, `check_main_branch`, `check_prerequisites`, `_attempt_rebase_and_push`, `prepare_task_tracker`, `log_progress_summary`, `process_task_with_retry`, `prepare_llm_environment`, `check_and_fix`, `read_and_clear_blocked`, `rescue_commit`, `run_formatters`, `get_full_status`, `commit_changes`, `push_changes`, `run_finalisation`, `get_current_branch_name`, `get_latest_commit_sha`, `check_and_fix_ci`) | `steps.<helper>` |
| `core.get_step_progress` | `task_tracker_prep.get_step_progress` (or patch `steps.count_tracker_tasks`) |
| `core.check_formatter_config` | `mcp_coder.workflow_steps.commit.check_formatter_config` |
| `core.apply_final_label` | `mcp_coder.workflow_utils.runtime.apply_final_label` |
| `core.get_repo_flag` | `mcp_coder.workflows.implement.definition.get_repo_flag` |
| `core.time` (`side_effect=[_START, _END]`) | `core.time` `return_value=_START` and `mcp_coder.workflow_utils.runtime.time` `return_value=_END` (as `tests/workflows/create_plan/test_output_lines.py`) |
| `failure_reporting.get_diff_stat` | `definition.get_diff_stat` |
| `failure_reporting.handle_workflow_failure`, `core._fail` | `mcp_coder.workflow_utils.failure_handling.handle_workflow_failure` |

- `conftest.py`: the autouse `_stub_head_sha` patches `steps.get_latest_commit_sha`. Add one fixture,
  e.g. `failure_handler`, that patches `failure_handling.handle_workflow_failure` and a helper
  `reported(mock) -> tuple[WorkflowFailure, str]` reading `call_args[0][0]` / `call_args[0][1]`
  (the runtime calls it positionally).
- Tests that asserted `_fail(reason, stage=..., message=..., work_saved=..., next_step=...)` now assert
  on the reported `WorkflowFailure` (`category` = label ID, `stage`, `message`, `next_step is None`) and the
  comment (`**Category:** …`, `**Work saved:** …`, `**Next step:** …`, heading `## ❌ Implementation Failed`).
  The 22 `call_args[1][…]` / `.kwargs[…]` reads become positional reads.
- `test_core_safety_net.py`: deliberate vs net now share one handler; tell them apart by the comment
  heading (`Failed` vs `Crashed`) and assert it was called once.
- `test_core_auth.py`: drop the `_fail` import; assert through the handler.
- `test_failure_reporting.py`: `TestFailComment` / `TestFail` / `TestDeliberateFailurePathsThroughWorkflow`
  become workflow-level tests in `test_core_failure_categories.py` (comment fields, Category per
  reason, Work saved after Error, Next step only when set, Build URL, Elapsed); then delete the file.
- `test_phase_lines.py`: tracker-prep failure still ends `task_tracker_prep` with `status=error`.
- `test_output_lines.py`: `test_implement_output_line_set` and `TestEndLine` stay line-for-line identical
  (`"Implement: final checks"`, `"Implement: CI check"`, end lines); `test_workflow_logs_the_table_once_at_info`
  still sees one INFO and two DEBUG summaries.
- New in `test_core_workflow.py`: the branch_moved banner has no `Next step:` line while the comment has it.

## Done when

- `core.py` reads as the summary's script; `run_implement_workflow`, `body` and `_run_task` hotspots
  are gone or ≤ 15 with no `noqa: C901` left in `core.py` or `task_processing.py`.
- `failure_reporting.py`, `_fail`, `_comment_parts`, `Progress` and the `build_comment` closure no longer exist.
- The end line and success label come from `IMPLEMENT`.
- The import contract passes with `implement.core` listed; all tests pass.
- If an existing test asserts behaviour that the runtime cannot reproduce and the summary does not list it as an
  accepted deviation, write one line to `pr_info/.blocked.txt` naming the test and stop.
