# Summary — #1649 MLflow run context: workflow, step name, repo/issue, version, Jenkins build tags

## Goal

Make every MLflow step groupable and linkable:

- per step (`step_N_all_params.json`): `workflow`, `step_name`, and on Jenkins the archived
  stream-file URL — also for failed / timed-out steps;
- per new run (tags): `workflow`, `repo`, `issue_number`, `branch_name`, `mcp_coder_version`,
  and on Jenkins only `ci.job_name`, `ci.build_number`, `ci.build_url`, `ci.executor`;
- `tools/workflow_timing/logging_coverage.py` reports these fields for workflow steps.

## Architectural / design changes

1. **Workflow context variable** — new leaf module `src/mcp_coder/llm/run_context.py`
   (`ContextVar[str | None]`, `set_workflow()` / `get_workflow()`). `cli/main.py` sets it once
   per process from `_command_name(args).replace(" ", "-")` (e.g. `check-branch-status`).
   No parameter is threaded through shared helpers (`check_and_fix_ci`,
   `generate_commit_message_with_llm`, `refresh_pr_description`, `run_rebase_workflow`).
   A future move of `prompt_llm` into threads must use `contextvars.copy_context()`.
2. **One read site for the workflow** — `mlflow_conversation` copies its metadata and does
   `setdefault("workflow", get_workflow())`. This covers both `prompt_llm` and the `prompt`
   command's direct `mlflow_conversation` call. (KISS: `prompt_llm` itself does not read the
   context; the logged result is identical.)
3. **`step_name` is an explicit `prompt_llm` keyword** (default `None`), put into the metadata.
   Every workflow call site passes its name; existing `store_session` names are reused.
4. **One per-step builder** — `step_params(prompt, metadata, provider)` in `mlflow_logger.py`
   returns the `step_N_all_params.json` dict. Phase 1 of `mlflow_conversation` writes it next to
   `step_N_prompt.txt` (so failed / killed steps keep `workflow` and `step_name`); phase 2
   (`_log_step_params_and_artifacts`) rewrites it with the same builder, so phase 2 cannot drop
   a field. Stable run params are unchanged (MLflow params are immutable per run).
5. **Run tags and stream-file URL live in `mlflow_conversation_logger.py`** (no new module):
   - `_run_tags(metadata)` — computed only when a run is *created* (not when resuming), in its
     own try/except so a failure (e.g. git remote lookup) never breaks the LLM call; `None` /
     empty values dropped; fixed env list, never an environment dump.
   - `_archived_stream_url(response_data)` — `<BUILD_URL>artifact/<path relative to WORKSPACE>`
     when `BUILD_URL` and `WORKSPACE` are set and the file lies under `WORKSPACE` (resolved,
     case-folded path parts; works on Linux CI and Windows executors); takes `response_data` and
     reads `raw_response["stream_file"]` inside its guard; never raises. Phase 2 puts
     it into the metadata as `stream_file_url`, which the builder writes.
   - `mcp_coder_version` via `importlib.metadata.version("mcp-coder")` with the
     `"0.0.0.dev0+unknown"` fallback (as `_depcheck.py`), never `from mcp_coder import __version__`.
6. **New layer edge** `mcp_coder.llm` → `mcp_coder.mcp_workspace_git` (`get_repository_identifier`,
   `extract_issue_number_from_branch`), declared in `tach.toml`. `mlflow_logger` gains no new
   imports (`mlflow_logger_no_cycles` unaffected).

### Decisions taken in planning

- Task tracker: `prepare_task_tracker` creates a second `AskLLM` binding with
  `step_name="task_tracker_repair"` and passes it to `_repair`, which uses it for the restructure
  rounds only (the reset-and-populate path keeps `task_tracker`).
- Review: `_run_reviewer` gets `retry: int = 0`; the empty-report loop in `review/core.py`
  enumerates (`for retry in range(...)`). Names are built inside `reviewer.py`.
- The relative artifact path is URL-quoted with `urllib.parse.quote` (keeps `/`).
- Jenkins workflows for the coverage filter: `create-plan`, `review-plan`, `implement`,
  `review-implementation`, `create-pr`, `fix-conflict`, `fix-ci`.

### Step names

| Workflow / helper | step_name |
|---|---|
| create-plan | `plan_analysis`, `plan_simplify`, `plan_create` |
| implement | `step_{n}`, `step_{n}_check_{turn}`, `finalisation`, `task_tracker`, `task_tracker_repair` |
| review | `review_round_{n}`, `review_round_{n}_retry_{k}`, `review_round_{n}_apply`, `supervisor_round_{n}`, `supervisor_round_{n}_repair_{k}` |
| CI (`workflow_steps/ci.py`) | `ci_analysis_{n}`, `ci_fix_{n}` |
| rebase (`workflows/rebase.py`) | existing `conflict_{n}`, `conflict_{n}_retry`, `fix_{n}` |
| create-pr | `pr_summary` |
| PR description refresh | `pr_description_refresh` |
| commit message | `commit_message` |

## Files created / modified

Created:
- `src/mcp_coder/llm/run_context.py`
- `tests/llm/test_run_context.py`
- `tests/llm/test_mlflow_step_params.py`
- `tests/llm/test_mlflow_run_tags.py`
- `tests/workflows/implement/test_step_names.py`
- `tests/workflow_steps/test_step_names.py`
- `tests/tools/workflow_timing/test_logging_coverage.py`

Modified:
- `src/mcp_coder/cli/main.py`
- `src/mcp_coder/llm/interface.py`
- `src/mcp_coder/llm/mlflow_conversation_logger.py`
- `src/mcp_coder/llm/mlflow_logger.py`
- `tach.toml`
- `docs/configuration/mlflow-integration.md`
- `src/mcp_coder/workflows/implement/task_processing.py`, `check_loop.py`, `finalisation.py`, `task_tracker_prep.py`
- `src/mcp_coder/workflows/review/reviewer.py`, `src/mcp_coder/workflows/review/core.py`
- `src/mcp_coder/workflows/create_plan/core.py`, `src/mcp_coder/workflows/create_pr/core.py`, `src/mcp_coder/workflows/rebase.py`
- `src/mcp_coder/workflow_steps/ci.py`, `src/mcp_coder/workflow_steps/pr_description.py`, `src/mcp_coder/workflow_utils/commit_operations.py`
- `tools/workflow_timing/_sources.py`, `tools/workflow_timing/logging_coverage.py`
- `tests/conftest.py`, `tests/cli/test_main.py`, `tests/llm/test_interface_mlflow.py`,
  `tests/llm/test_mlflow_conversation_logger.py`, plus existing workflow tests whose exact
  `prompt_llm` call assertions change.
- Step-name tests in the existing files of their modules:
  `tests/workflows/implement/test_check_loop_fix_turns.py`, `test_finalisation.py`,
  `test_task_tracker_repair.py`; `tests/workflows/create_plan/test_prompt_execution.py`;
  `tests/workflows/create_pr/test_generation.py`; `tests/workflows/rebase/test_llm_steps.py`;
  `tests/workflows/review/test_reviewer.py`; `tests/workflow_steps/test_pr_description.py`;
  `tests/workflow_utils/test_commit_operations.py`.

## Constraints (all steps)

- 750-line limit (CI `file-size`, not allowlisted). `create_plan/core.py` (735),
  `workflow_steps/ci.py` (724), `create_pr/core.py` (719), `review/core.py` (718),
  `rebase.py` (705) gain only one `step_name=` line per call (plus the review retry index).
  No restructuring, no `.large-files-allowlist` entry. Near-limit test files
  (`tests/workflow_steps/test_ci.py` 744, `tests/workflows/implement/test_task_processing.py` 724)
  get only edits to existing assertions; new tests go into the new test files listed above.
- Tests touching tags or step params must `monkeypatch.delenv(..., raising=False)` (or set)
  `JOB_NAME`, `BUILD_NUMBER`, `BUILD_URL`, `WORKSPACE`, `EXECUTOR_NUMBER` — pytest itself runs
  inside Jenkins builds.
- Unchanged: stable params and `log_conversation`'s three artifacts
  (`tests/llm/test_mlflow_logger.py`, `tests/llm/test_mlflow_logger_sessions.py`);
  `prompt_llm_stream` (no workflow uses it).
- After each step: `run_format_code`, `run_mypy_check`, `run_ruff_check`, targeted pytest with the
  unit-marker filter (see `.claude/CLAUDE.md`); steps touching `llm/` also `run_lint_imports_check`
  and `run_tach_check`; steps touching large files also `check_file_size`.
