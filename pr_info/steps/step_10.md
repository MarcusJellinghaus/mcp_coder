# Step 10: `implement` — end line with duration, only on label success

## LLM prompt

Read `pr_info/steps/summary.md` (section "End lines"), then implement
`pr_info/steps/step_10.md`. Tests first, then `workflows/implement/core.py`.
Run the checks listed in the summary; one commit.

## WHERE

- `src/mcp_coder/workflows/implement/core.py` (Steps 6–7 at the end of `body()`)
- Tests: `tests/workflows/implement/test_output_lines.py`

## WHAT / HOW

- Import `format_elapsed_time` from `mcp_coder.workflow_utils.failure_handling`.
- After `rc = apply_final_label(...)`: `if rc != 0: return rc` (no end line).
- End lines at OUTPUT with `format_elapsed_time(time.time() - start_time)`:
  - completed > 0:
    `Implement workflow completed successfully! Processed %d task(s) in %s.`
    then `log_progress_summary(project_dir, logging.DEBUG)` (step 8);
  - else: `No incomplete implementation tasks found - workflow complete in %s.`

## ALGORITHM

```
rc = apply_final_label(...) if update_issue_labels else 0
if rc: return rc
elapsed = format_elapsed_time(time.time() - start_time)
log OUTPUT completion line with elapsed (either branch)
return 0
```

## DATA

Exit code unchanged (0 / 1).

## Tests

With the existing core-test mocks of `run_implement_workflow`:

- Success with one task → OUTPUT
  `Implement workflow completed successfully! Processed 1 task(s) in <d>.`
  (patch `time.time` or assert with a regex `in \d+s\.$`); it does not match
  `SECTION_PATTERN`.
- No tasks → OUTPUT `No incomplete implementation tasks found - workflow complete in …`.
- `apply_final_label` returning 1 → no end-line record at any level, rc == 1.
- **Exact OUTPUT set** (`test_implement_output_line_set`): `run_implement_workflow`
  with `update_issue_labels=True` (`IssueManager` mocked, `apply_final_label`
  real), `time.time` patched so the elapsed text is fixed. Do **not** reuse the
  core-test mocks that patch `mcp_coder.workflows.implement.core.process_task_with_retry`:
  the step start line is logged inside `process_single_task`, so the task path
  must run. Mock boundary:
  - **Run for real:** `process_task_with_retry`, `process_single_task`, the
    per-task and final `check_and_fix` / `_run_group` (`check_loop`), and
    `check_and_fix_ci`.
  - **Patched at their lookup sites in `task_processing`:**
    `mcp_coder.workflows.implement.task_processing.prompt_llm` (its side effect
    is the tracker update: it rewrites `pr_info/TASK_TRACKER.md` on disk with
    step 2's boxes ticked and writes a changed file, so the round counts as
    progress), `…task_processing.commit_changes` → True,
    `…task_processing.push_changes` → True, `…task_processing.run_formatters` → True,
    `…task_processing.store_session`, and `…task_processing.get_full_status` if
    the change check needs it.
  - **Patched at their lookup sites in `check_loop`:**
    `mcp_coder.workflows.implement.check_loop.load_toolkit` and
    `…check_loop.run_request` (results per entry as in the scenario below),
    `…check_loop.prompt_llm` (the final-check fix turn),
    `…check_loop.commit_all_changes`, `…check_loop.push_changes`,
    `…check_loop.run_formatters`, `…check_loop.store_session`.
  - **Patched in `core`:** the rebase (`_attempt_rebase_and_push` → `ok`),
    `prepare_task_tracker` left real on an already-populated tracker,
    `run_formatters` / `get_full_status` / `commit_changes` / `push_changes` /
    `get_current_branch_name` / `get_latest_commit_sha` as the existing core
    tests do, and the CI externals of `check_and_fix_ci` (mocked
    `CIResultsManager`, `time.sleep`).
  If a patch target above is not where the name is looked up at implementation
  time, patch the name in the module that calls it; keep `process_single_task`
  and `check_and_fix` unpatched.
  Scenario: the rebase returns `ok`; the tracker on disk is already
  populated (so no `Implement: task tracker preparation` line) and has two
  steps, step 1 done and step 2 (`### Step 2: Title`) open; one task run
  completes step 2 with clean per-task checks (0 fix turns, summary lines at
  INFO); no open tasks remain (so no `Implement: finalisation` line); the final
  checks report one finding on the first run (mocked `run_request`), one fix
  turn, then all ok; `check_and_fix_ci` runs for real with a mocked
  `CIResultsManager` whose first poll returns `success` on the pushed SHA.
  With `caplog.set_level(OUTPUT)`, the list of `r.getMessage()` for
  `r.levelno == OUTPUT`, in order, **equals** (not includes) exactly:

  ```
  Rebase result: ok
  Tracker: 2 steps, 1 done, 1 open
  Implement step 1/2: done in an earlier run
  Implement step 2/2: Title
  Implement: final checks
  <check request>: <status with finding> (<s> s): <summary>
  <test request>: <status> (<s> s): <summary>
  <check request>: ok (<s> s): <summary>
  <test request>: ok (<s> s): <summary>
  Checks passed after 1 fix turns
  Implement: CI check
  CI_PASSED: Pipeline succeeded (sha: <sha7>)
  Successfully updated issue #<n> label: <implementing> → <code review>
  Implement workflow completed successfully! Processed 1 task(s) in <elapsed>.
  ```

  Take the summary-line texts from `check_loop._run_group` with the mocked
  request results (step 9); if the first run stops after the check group
  without running the tests, drop that run's test line. Equality checks the
  no-duplicates rule: no `Found next task`, `Running final checks…`,
  `Checking CI pipeline status...`, `Checks passed after 0 fix turns`,
  `TASK TRACKER PROGRESS SUMMARY` or `Final Progress:` record at OUTPUT. The
  lines matching `SECTION_PATTERN` are exactly the four `Implement…: ` lines
  (earlier step, step 2, final checks, CI check); every other line matches
  nothing.
