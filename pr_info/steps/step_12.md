# Step 12: Review lanes — end lines

## LLM prompt

Read `pr_info/steps/summary.md` (section "End lines"), then implement
`pr_info/steps/step_12.md`. Tests first (extend
`tests/workflows/review/test_output_lines.py`), then the code. The
`REVIEW HANDED OFF` WARNING banner and the `_fail` paths stay unchanged. Run
the checks listed in the summary; one commit.

## WHERE

- `src/mcp_coder/workflows/review/core.py` (dismiss call site)
- `src/mcp_coder/workflows/review/handoff.py` (`_route_to_human`)

## WHAT / HOW

Import `format_elapsed_time` from `mcp_coder.workflow_utils.failure_handling`
and `OUTPUT`. The lane name is `config.stage_label` (`Code review` /
`Plan review`), so the line never starts with `<lane>[ <run>] round <r>: `.

- `core.py`, successful dismiss: replace `return _set_label(...)` with

  ```python
  rc = _set_label(config, project_dir, config.success_label_id, update_issue_labels)
  if rc == 0:
      logger.log(OUTPUT, "%s: dismissed after %d round(s) in %s",
                 config.stage_label, round_number,
                 format_elapsed_time(time.time() - start_time))
  return rc
  ```

- `handoff._route_to_human`: same pattern around its final `_set_label`:
  `"%s: handed off after %d round(s) (%s) in %s", config.stage_label,
  round_number, reason, format_elapsed_time(time.time() - start_time)`
  (`reason` is the value after the `_REBASE_HANDOFF` override).
- Not in `_set_label` (it returns early when labels are off and knows no round).

## ALGORITHM

```
rc = _set_label(...)
if rc == 0: log OUTPUT end line with stage_label, rounds, outcome, elapsed
return rc
```

## DATA

Exit codes unchanged.

## Tests

- Dismiss in round 2 → OUTPUT `Code review: dismissed after 2 round(s) in …`;
  does not match `SECTION_PATTERN`.
- Escalate → OUTPUT `… handed off after 1 round(s) (<reason>) in …`; the
  `REVIEW HANDED OFF` WARNING banner is still logged.
- `apply_final_label` returning 1 (with `update_issue_labels=True`) → no end line.
- A failing round (`_fail`) → no end line.
- Extend step 11's exact-set test `test_review_output_line_set`: the expected
  list ends with `Code review: dismissed after 2 round(s) in <elapsed>`. Patch
  `time.time` in `review/core.py` so the elapsed text is fixed, and keep the
  equality assertion. The end line does not match `SECTION_PATTERN`.
