# review-plan review log 1

## Round 1 — 2026-11-29

**Findings**:

pr_info/steps/step_11.md:76 — medium — The issue's Tests section asks, for each command, for the complete set of OUTPUT lines (via `caplog`) including one unusual case. Only `implement` gets that full-set assertion (step_10). Review lanes, create-plan (step_13.md:48 says "includes"), create-pr (step_14/15) and fix-ci/fix-conflict (step_16) only check individual lines. As a result the no-duplicates rule and "no other OUTPUT line matches `SECTION_PATTERN`" go untested for those commands. Add one exact-set test per command (e.g. review: a tasks round with CI red mid-loop, then dismiss; create-pr: a phase-B CI failure; fix-ci: a CI failure and a fix).
pr_info/steps/step_16.md:37 — medium — fix-ci only gets a `New commits were pushed…` assertion. The issue requires a fix-ci OUTPUT-set test with a CI-failure case, to prove fix-ci with auto-merge prints one set of CI results (check_and_fix_ci at OUTPUT, auto-merge polls at INFO).
pr_info/steps/step_3.md:56 — low — The issue's Tests section requires "the PR-health escalation at INFO". Step 3 leaves `_escalate` unchanged (line 40) but has no test pinning that it still logs at INFO.
pr_info/steps/step_1.md:61 — low — The tests for the moved `_classify_ci_exception` stay in `test_ci_exception_classification.py`. The mirror rule ("misplaced tests move to their module's test file") puts them in `tests/workflow_steps/test_ci_errors.py`; move the file in the same step.
pr_info/steps/step_16.md:45 — low — The `rebase_with_llm_fallback` (in `workflows/rebase_automated.py`) test is placed in `tests/workflows/fix_conflict/test_output_lines.py`. Its existing home is `tests/workflows/rebase/test_rebase_automated.py`, which keeps the tests mirroring the source.

**Decisions**:

tasks

- In the plan steps for the review lanes (step_11.md), create-plan (step_13.md), create-pr (step_14.md/step_15.md) and fix-ci/fix-conflict (step_16.md), add one exact-set OUTPUT-line test per command using `caplog`. Each test asserts the complete list of OUTPUT lines, which checks the no-duplicates rule and that no other OUTPUT line matches `SECTION_PATTERN`. Each test covers one unusual case: review is a tasks round with CI red mid-loop, then dismiss. create-plan is an exact-set assertion, not 'includes'. create-pr is a phase-B CI failure. fix-conflict is its own unusual case.
- In step_16.md, add the fix-ci exact-set OUTPUT test with a CI failure followed by a fix and auto-merge enabled. Assert that only one set of CI result lines appears at OUTPUT: check_and_fix_ci logs at OUTPUT and the auto-merge polls log at INFO.
- In step_3.md, add a test that pins the PR-health escalation (`_escalate`) to logging at INFO, not OUTPUT, as the issue's Tests section requires.
- In step_1.md, move the tests for the moved `_classify_ci_exception` from `test_ci_exception_classification.py` to `tests/workflow_steps/test_ci_errors.py` in the same step, so the tests mirror the source module.
- In step_16.md, put the `rebase_with_llm_fallback` test in `tests/workflows/rebase/test_rebase_automated.py` instead of `tests/workflows/fix_conflict/test_output_lines.py`, so the tests mirror the source module.

**Changes**:

applied
applied
applied
applied
applied
applied

## Round 2 — 2026-11-29

**Findings**:

pr_info/steps/step_10.md:48 — medium — The end-to-end `implement` OUTPUT-set test is the only per-command test not written as an exact, in-order equality list. Its line list also leaves out OUTPUT lines the run will emit: `Rebase result: …` (already OUTPUT, `implement/core.py:135`, inside `run_implement_workflow`), plus step 8's `Tracker: …` line and any `done in an earlier run` lines. As written, the no-duplicates rule and "no other OUTPUT line matches `SECTION_PATTERN`" are not checked for `implement`. Spell out the exact expected list and assert equality, as steps 11/13/15/16 do.
pr_info/steps/step_12.md:22 — low — Step 12 adds the end-line block to `review/core.py` (712 lines, limit 750) after step 11 has already grown it. The file-size fallback (move `_CI_NOTE` / `EMPTY_REPORT_RETRIES` to `review/steps.py`) appears only in step 11, so step 12 can go over the limit with no plan for it. Repeat the fallback in step 12.

**Decisions**:

tasks

- In step_10.md, rewrite the end-to-end `implement` OUTPUT-set test as one exact, in-order equality assertion over all OUTPUT lines from `caplog`, matching the style of steps 11/13/15/16. The expected list must include every OUTPUT line the run emits: the existing `Rebase result: …` line from `implement/core.py:135`, step 8's `Tracker: …` line, and any `done in an earlier run` lines the scenario triggers. The assertion then covers the no-duplicates rule and that no other OUTPUT line matches `SECTION_PATTERN`.

**Changes**:

applied
applied

## Round 3 — 2026-11-29

**Findings**:

pr_info/steps/step_10.md:48 — high — The exact-set test `test_implement_output_line_set` contradicts itself. It says to use "the existing core-test mocks", and those patch `mcp_coder.workflows.implement.core.process_task_with_retry` (`tests/workflows/implement/test_core*.py`). Yet its expected list contains `Implement step 2/2: Title`, which step 7 logs inside `process_single_task`, and it requires real per-task checks (0 fix turns, summary lines at INFO). With those mocks the start line is never logged, so the equality assertion cannot pass as written. Name the mock boundary instead: `process_task_with_retry` / `process_single_task` and the per-task `check_and_fix` run for real, while the LLM call, `commit_changes`, `push_changes`, the tracker update and `run_request` are patched inside `task_processing` / `check_loop`.

**Decisions**:

tasks

- In step_10.md (around line 48), rewrite the mock setup for `test_implement_output_line_set` so it does not reuse the core-test mocks that patch `mcp_coder.workflows.implement.core.process_task_with_retry`. Name the mock boundary explicitly. `process_task_with_retry`, `process_single_task` and the per-task `check_and_fix` run for real. The LLM call, `commit_changes`, `push_changes`, the tracker update and `run_request` are patched at their lookup sites in `task_processing` / `check_loop`. Then `Implement step 2/2: Title`, the 0-fix-turn checks and the summary lines at INFO are actually produced, and the exact equality assertion can pass.

**Changes**:

applied
applied

## Round 4 — 2026-11-29

**Findings**:

pr_info/steps/step_1.md:64 — medium — Step 1 moves the whole of `test_ci_exception_classification.py` to `tests/workflow_steps/test_ci_errors.py`, but that file also holds `TestPollExceptionClassification` (calls `_poll_for_ci_completion`) and `TestWaitForNewCiRunNoRetryOnException` (calls `_wait_for_new_ci_run`). Both functions stay in `ci.py`, so after the move those tests sit in the file for the wrong module, against the mirror rule ("map each test to the module it calls"). Fix: move only `TestClassifyCiException` to `test_ci_errors.py` and keep the other two classes in a file that tests `ci.py`.
pr_info/steps/step_10.md:57 — medium — The mock boundary for `test_implement_output_line_set` patches only `prompt_llm`, `commit_changes`, `push_changes`, `run_formatters`, `store_session` and `get_full_status` in `task_processing`. `process_single_task` also calls `llm_permissions`, `get_prompt`, `resolve_prompt_slots` and `prepare_llm_environment` before the LLM call, and its broad `except` turns a failure there into `TaskOutcome(False, "error")`. In a tmp project with no toolkit or prompts, the run likely fails before the start line. Fix: add these to the list of names patched in `task_processing`, or reuse the fixture of the existing `test_task_processing_*` tests.

**Decisions**:

dismiss

**Changes**:

dismiss
