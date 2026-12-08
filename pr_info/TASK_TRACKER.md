# Task Status Tracker

## Instructions for LLM

This tracks **Feature Implementation** consisting of multiple **Tasks**.

**Summary:** See [summary.md](./steps/summary.md) for implementation overview.

**How to update tasks:**

1. Change [ ] to [x] when implementation step is fully complete (code + checks pass)
2. Change [x] to [ ] if task needs to be reopened
3. Add brief notes in the linked detail files if needed
4. Keep it simple - just GitHub-style checkboxes

**Task format:**

- [x] = Task complete (code + all checks pass)
- [ ] = Task not complete
- Each task links to a detail file in steps/ folder

---

## Tasks

### Step 1: Workflow context variable, set by the CLI
See [step_1.md](./steps/step_1.md)

- [x] Implementation: `llm/run_context.py`, `cli/main.py` sets workflow, autouse reset fixture in `tests/conftest.py`, tests in `tests/llm/test_run_context.py` and `tests/cli/test_main.py`
- [x] Quality checks (format, mypy, ruff, targeted pytest, lint-imports, tach) — fix all issues
- [x] Commit message prepared

### Step 2: `step_name` in `prompt_llm`, workflow in metadata, per-step params in phase 1
See [step_2.md](./steps/step_2.md)

- [x] Implementation: `step_params` in `mlflow_logger.py`, workflow `setdefault` + phase-1 `step_N_all_params.json` in `mlflow_conversation_logger.py`, `prompt_llm(step_name=...)`, tests in `tests/llm/`
- [x] Quality checks (format, mypy, ruff, targeted pytest, lint-imports, tach) — fix all issues
- [x] Commit message prepared

### Step 3: Run tags on new MLflow runs
See [step_3.md](./steps/step_3.md)

- [x] Implementation: `_run_tags` / `_mcp_coder_version` in `mlflow_conversation_logger.py`, `tach.toml` edge `mcp_coder.llm` → `mcp_coder.mcp_workspace_git`, `tests/llm/test_mlflow_run_tags.py`, autouse `_run_tags` patch in existing llm tests
- [x] Quality checks (format, mypy, ruff, targeted pytest, lint-imports, tach) — fix all issues
- [x] Commit message prepared

### Step 4: Archived stream-file URL in `step_N_all_params.json` + docs
See [step_4.md](./steps/step_4.md)

- [x] Implementation: `_archived_stream_url`, phase-2 `stream_file_url`, guarded `tool_trace` lookup, URL tests, `docs/configuration/mlflow-integration.md`
- [x] Quality checks (format, mypy, ruff, targeted pytest, lint-imports, tach) — fix all issues
- [x] Commit message prepared

### Step 5: `step_name` in the implement workflow
See [step_5.md](./steps/step_5.md)

- [x] Implementation: `step_name` in `task_processing.py`, `check_loop.py`, `finalisation.py`, `task_tracker_prep.py` (`repair_ask` binding); tests in `test_step_names.py` and existing implement test files
- [x] Quality checks (format, mypy, ruff, targeted pytest) — fix all issues
- [x] Commit message prepared

### Step 6: `step_name` in the review workflows (reviewer, supervisor, retries)
See [step_6.md](./steps/step_6.md)

- [x] Implementation: `_run_reviewer(retry=...)` and `_get_verdict` names in `reviewer.py`, retry index in `review/core.py` loop, tests in `tests/workflows/review/test_reviewer.py`
- [x] Quality checks (format, mypy, ruff, targeted pytest, check_file_size) — fix all issues
- [x] Commit message prepared

### Step 7: `step_name` in create-plan, create-pr and rebase
See [step_7.md](./steps/step_7.md)

- [x] Implementation: one `step_name=` per call in `create_plan/core.py`, `create_pr/core.py`, `rebase.py`; tests in the existing test files of those modules
- [x] Quality checks (format, mypy, ruff, targeted pytest, check_file_size) — fix all issues
- [x] Commit message prepared

### Step 8: `step_name` in the shared helpers: CI, PR description refresh, commit message
See [step_8.md](./steps/step_8.md)

- [x] Implementation: one `step_name=` per call in `workflow_steps/ci.py`, `pr_description.py`, `commit_operations.py`; tests in `tests/workflow_steps/test_step_names.py`, `test_pr_description.py`, `test_commit_operations.py`
- [x] Quality checks (format, mypy, ruff, targeted pytest, check_file_size) — fix all issues
- [x] Commit message prepared

### Step 9: `tools/workflow_timing`: report workflow, step name, stream URL and tags
See [step_9.md](./steps/step_9.md)

- [x] Implementation: `mlflow_steps` in `_sources.py`, `step_field_counts` and coverage output in `logging_coverage.py`, `tests/tools/workflow_timing/test_logging_coverage.py`
- [x] Quality checks (format, mypy, ruff, targeted pytest, full unit suite) — fix all issues
- [x] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the base branch, address findings
- [ ] PR summary prepared
