# Summary — #1889: fix_ci, fix_conflict and create_pr as layered workflow scripts

Parent epic: #1884. Builds on #1886 (workflow runtime), #1901 (`WorkflowAbort.fields`,
`None` removes a label, int return rule), #1890 (rebase package), #1887 / #1888 (implement
and review conversions). Paths are relative to `src/mcp_coder/` unless they start with
`tests/` or `docs/`.

## Goal

Every label-driven workflow reports failures through the workflow runtime
(`workflow_utils/runtime.py`, documented in `docs/architecture/workflows.md`). After this
change no workflow owns a failure helper: `fix_ci/core.py::_fail`,
`fix_conflict/core.py::_fail` and `create_pr/helpers.py::handle_create_pr_failure` (with its
`core._handle_create_pr_failure` alias and the nested `fail()` closure) are gone.

## Architectural / design changes

### Runtime additions (backward-compatible)

| Addition | Purpose |
|---|---|
| `WorkflowDefinition.crash_label_id: str \| None = None` | Crash label differs from the general failure label. `run_workflow` passes `crash_label_id or failure_labels["general"]` to the crash net. |
| `RunContext.auto_merge: bool = False` (last field) | Scripts read `run.auto_merge` (name matches `CommandContext.auto_merge`). |
| `run_workflow_result(run, script) -> tuple[int, object \| None]` | Returns the exit code and the script's return value; `run_workflow` returns its `[0]`. create_pr's phase A hands its result (issue number) to phase B through it. |

No change to `failure_handling.py` (667/750 lines).

### New shared steps (`workflow_steps/`, rule of two)

| Step | Module | Used by |
|---|---|---|
| `current_branch(run) -> str \| None` (phase `branch_lookup`, ERROR "Could not determine current branch") | `workflow_steps/branch.py` (new) | fix_ci, fix_conflict |
| `head_sha(run) -> str \| None` | `workflow_steps/branch.py` | fix_ci, create_pr phase B |
| `refresh_if_head_moved(run, branch, head_before) -> None` (OUTPUT "New commits were pushed; refreshing PR description" + `refresh_pr_description`) | `workflow_steps/branch.py` | fix_ci, create_pr phase B |
| `auto_merge_after_fix(run, branch) -> int` (resolve issue → `run_auto_merge` → `finish_auto_merge`, `from_label_id=run.definition.busy_label_id`) — terminal outcome step | `workflow_steps/merge_finish.py` | fix_ci, fix_conflict |
| `post_branch_moved_notice(run, *, issue_number, stage, llm_detail) -> None` — notice step (comment posted, run continues) | `workflow_steps/notices.py` (new) | fix_conflict, create_pr phase B |

`head_sha` and `refresh_if_head_moved` share one module so tests patch
`get_latest_commit_sha` in one place.

### Per-workflow layering (as #1886: definition / steps / script / entry point)

- **fix_ci**: `definition.py` (`FIX_CI`: failure label `pr_ci_failed` for every reason,
  `crash_label_id="ci_fix_failed"`, success label `pr_created`, `failed_parts` adds the
  Category from its own 6-entry table), `steps.py` (`fix_ci_until_green`), script `fix_ci(run)`.
- **fix_conflict**: `definition.py` (`FIX_CONFLICT`: `pr_merge_conflict`,
  `crash_label_id="merge_conflict_failed"`, success `pr_created`, `failed_parts` removes
  Stage / Error), `steps.py` (rebase, `merge_verdict`, `verdict_abort`, branch-moved notice,
  unknown-state note, end line), script `fix_conflict(run)`. The end line is logged by a step
  before any label or merge.
- **create_pr**: two runtime calls with two definitions, `PHASE_A` (crash →
  `pr_creating_failed`) and `PHASE_B = replace(PHASE_A, crash_label_id="pr_created")`.
  - `pr_ops.py` (new, technical): the five git / GitHub helpers moved out of `core.py`.
  - `steps.py` (new): phase A steps and the entry-point steps (linkage, resume lookup,
    closing-references fallback — never raise).
  - `post_creation.py`: phase B steps; the polling step `check_mergeability_and_ci(run, branch)`
    keeps its body (rebase once on `dirty`, re-poll, CI wait) and posts the branch-moved
    notice through the shared notice step.
  - `core.py`: entry point, phase A script `create_pr(run, *, existing_pr)` returning
    `PhaseAResult`, phase B script `post_creation_checks(run) -> int` with the final-label rules.

### Script simplifications agreed in review

- fix_ci's CI step returns `(green, llm_abort)` and **raises** the branch-moved abort itself,
  so the script refreshes before raising any returned abort and never refreshes on branch
  moved or a crash.
- create_pr phase B keeps one polling step for mergeability + CI; the script shows refresh,
  auto-merge gating and the final-label / exit-code rules.
- Phase A receives only the open PR's number (`int | None`), so the script needs no
  `mcp_workspace_github` type import.

### Import contract

`.importlinter` `workflow_scripts.source_modules` gains
`mcp_coder.workflows.fix_ci.core`, `mcp_coder.workflows.fix_conflict.core`,
`mcp_coder.workflows.create_pr.core`.

### Listed behaviour deviations (for the PR description)

- fix_ci / fix_conflict "Failed" comments gain an Elapsed line (runtime always adds it).
- fix_conflict's verdict failure comment is now reported after the `merge_verdict` phase ends
  (was inside it).
- fix_conflict's end-line duration uses `run.start_time` (`time.time()`) instead of
  `time.monotonic()`.

## Files

### Created

- `src/mcp_coder/workflow_steps/branch.py`
- `src/mcp_coder/workflow_steps/notices.py`
- `src/mcp_coder/workflows/fix_ci/definition.py`, `src/mcp_coder/workflows/fix_ci/steps.py`
- `src/mcp_coder/workflows/fix_conflict/definition.py`, `src/mcp_coder/workflows/fix_conflict/steps.py`
- `src/mcp_coder/workflows/create_pr/definition.py`, `src/mcp_coder/workflows/create_pr/steps.py`, `src/mcp_coder/workflows/create_pr/pr_ops.py`
- `tests/workflow_steps/test_branch.py`, `tests/workflow_steps/test_notices.py`
- `tests/workflows/fix_ci/test_steps.py`, `tests/workflows/fix_conflict/test_steps.py`, `tests/workflows/create_pr/test_steps.py`,
  `tests/workflows/create_pr/test_pr_ops.py`

### Modified

- `src/mcp_coder/workflow_utils/runtime.py`
- `src/mcp_coder/workflow_steps/merge_finish.py`
- `src/mcp_coder/workflows/fix_ci/core.py`, `src/mcp_coder/workflows/fix_conflict/core.py`
- `src/mcp_coder/workflows/create_pr/core.py`, `helpers.py`, `post_creation.py`, `pre_creation.py`, `summary.py`
- `.importlinter`
- `tests/workflow_utils/test_runtime.py`, `tests/workflow_steps/test_merge_finish.py`
- `tests/workflows/fix_ci/test_core.py`, `test_output_lines.py`, `test_phase_lines.py`
- `tests/workflows/fix_conflict/test_core.py`, `test_output_lines.py`, `test_phase_lines.py`
- `tests/workflows/create_pr/`: `conftest.py`, `test_workflow.py`, `test_workflow_labels.py`,
  `test_failure_handling.py`, `test_repository.py`, `test_output_lines.py`,
  `test_workflow_helpers.py`, `test_phase_lines.py`, `test_resume.py`, `test_parsing.py`,
  `test_post_creation.py`
- `tests/workflows/test_create_pr_integration.py`
- `docs/architecture/workflows.md`, `docs/architecture/architecture.md`,
  `docs/hub/data-inventory/issue.md`, `pr.md`, `repo.md`, `docs/repository-setup/github.md`

### Deleted (code, not files)

- `fix_ci/core.py::_fail`, `fix_conflict/core.py::_fail`, `_post_branch_moved_comment`
- `create_pr/helpers.py::handle_create_pr_failure` and its re-exports; `core._handle_create_pr_failure`,
  `core`'s re-exports of `parse_pr_summary` / `ensure_closing_reference`
- `post_creation.run_post_creation`, `post_creation.apply_post_creation_label`
- `pre_creation._resume_cleanup` (its injected callable)

## Steps

1. Runtime additions (`crash_label_id`, `auto_merge`, `run_workflow_result`).
2. fix_ci as a layered script (+ `workflow_steps/branch.py`, `auto_merge_after_fix`).
3. fix_conflict as a layered script (+ `workflow_steps/notices.py`).
4. create_pr: move the five technical helpers to `pr_ops.py` (no behaviour change).
5. create_pr phase A as a script (two runtime calls; phase B temporarily runs the old code).
6. create_pr phase B as a script.
7. Docs and final wrap-up.
