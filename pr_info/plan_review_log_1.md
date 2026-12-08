# review-plan review log 1

## Round 1 — 2026-12-08

**Findings**:

pr_info/steps/step_7.md:17 — medium — The new `tests/workflows/test_step_names.py` holds tests for three separate packages (`create_plan/core.py`, `create_pr/core.py`, `workflows/rebase.py`). The knowledge base requires tests to mirror the source layout. None of those packages' test files is near the size limit, so the tests should go into `tests/workflows/create_plan/`, `tests/workflows/create_pr/` and `tests/workflows/rebase/` (e.g. `test_prompt_execution.py`, `test_generation.py`, `test_llm_steps.py`).
pr_info/steps/step_8.md:16 — low — The commit-message `step_name` test is allowed to go into `tests/workflow_steps/test_step_names.py`, but `commit_operations.py` is in `workflow_utils`. Put that test under `tests/workflow_utils/` (the plan's own fallback) instead of leaving the choice open.
pr_info/steps/step_5.md:15 — low — `tests/workflows/implement/test_step_names.py` spans four modules. Only `test_task_processing.py` (724/750 lines) needs the size exception. The `check_loop`, `finalisation` and `task_tracker_prep` cases belong in their existing test files (`test_check_loop_fix_turns.py`, `test_finalisation.py`, `test_task_tracker_repair.py`).
pr_info/steps/step_4.md:27 — low — `result["response_data"].get("raw_response", {}).get("stream_file")` runs outside the helper that "never raises", and before `log_conversation`. If `raw_response` is not a dict, phase 2 skips both `log_conversation` and `end_run`. Pass `response_data` into `_archived_stream_url` and do the lookup inside its guard.
pr_info/steps/step_3.md:79 — low — The env-var hygiene rule only covers the new `test_mlflow_run_tags.py`. Existing tests that enter `mlflow_conversation` with a mocked logger that counts as enabled and a real `working_directory` (`tests/llm/test_interface_mlflow.py`, `tests/llm/test_mlflow_conversation_logger.py`) will now run `_run_tags`: a real git remote lookup, plus `ci.*` tags when pytest runs inside Jenkins. The plan should patch `_run_tags` or clear the env vars there.

**Decisions**:

tasks

- In pr_info/steps/step_7.md, drop the new tests/workflows/test_step_names.py. Put each step_name test in the existing test package that mirrors its source module: create_plan/core.py tests go under tests/workflows/create_plan/ (e.g. test_prompt_execution.py), create_pr/core.py tests under tests/workflows/create_pr/ (e.g. test_generation.py), and workflows/rebase.py tests under tests/workflows/rebase/ (e.g. test_llm_steps.py).
- In pr_info/steps/step_8.md, put the commit-message step_name test under tests/workflow_utils/, matching commit_operations.py's location. Remove the option to use tests/workflow_steps/test_step_names.py.
- In pr_info/steps/step_5.md, keep tests/workflows/implement/test_step_names.py only for task_processing cases, which need the size exception. Move the check_loop, finalisation and task_tracker_prep cases into test_check_loop_fix_turns.py, test_finalisation.py and test_task_tracker_repair.py.
- In pr_info/steps/step_4.md, pass response_data into _archived_stream_url and do the raw_response/stream_file lookup inside its never-raises guard. A raw_response that is not a dict must not skip log_conversation or end_run. Add a test where raw_response is not a dict and check that log_conversation and end_run still run.
- In pr_info/steps/step_3.md, extend the env-var hygiene rule to existing tests that enter mlflow_conversation with an enabled mocked logger (tests/llm/test_interface_mlflow.py, tests/llm/test_mlflow_conversation_logger.py). Patch _run_tags there, or clear the Jenkins env vars and stub the git remote lookup, so those tests make no real git calls and add no ci.* tags under Jenkins.

**Changes**:

applied
applied
applied
applied
applied
applied

## Round 2 — 2026-12-08

**Findings**:

pr_info/steps/step_6.md:15 — low — The new `tests/workflows/review/test_reviewer_step_names.py` only tests `reviewer.py`, which already has a mirroring test file (`tests/workflows/review/test_reviewer.py`, under 650 lines, not near the limit). Under the knowledge base's one-test-file-per-module rule and the round-1 decisions, these cases belong in `test_reviewer.py`.
pr_info/steps/step_8.md:16 — low — The new `tests/workflow_steps/test_step_names.py` mixes `ci.py` and `pr_description.py` cases. Only `test_ci.py` (744/750) needs the size exception. The `refresh_pr_description` case belongs in the existing `tests/workflow_steps/test_pr_description.py`.

**Decisions**:

tasks

- In pr_info/steps/step_6.md, drop the new tests/workflows/review/test_reviewer_step_names.py and put its reviewer.py step_name cases in the existing tests/workflows/review/test_reviewer.py.
- In pr_info/steps/step_8.md, put the refresh_pr_description step_name case in the existing tests/workflow_steps/test_pr_description.py. Keep tests/workflow_steps/test_step_names.py only for the ci.py cases, which need the size exception because test_ci.py is at 744/750 lines.

**Changes**:

applied
applied
applied

## Round 3 — 2026-12-08

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
