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
- An end-to-end OUTPUT line set for a run with one step and one fix turn in the
  final checks: start lines (step, final checks, CI check), check summaries,
  `Checks passed after 1 fix turns`, CI result, label line, end line; every
  start line matches `SECTION_PATTERN`, no other OUTPUT line does.
