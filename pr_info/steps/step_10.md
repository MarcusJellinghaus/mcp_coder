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
  with the existing core-test mocks, `update_issue_labels=True` (`IssueManager`
  mocked, `apply_final_label` real), `time.time` patched so the elapsed text is
  fixed. Scenario: the rebase returns `ok`; the tracker on disk is already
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
