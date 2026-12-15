# review-plan review log 1

## Round 1 — 2026-12-15

**Findings**:

`pr_info/steps/step_1.md:12` — low — WHERE names only `_report_abort` in `runtime.py`. The `WorkflowDefinition.failed_parts` attribute docstring ("Extra comment parts for a WorkflowAbort", runtime.py:47) is left as is, but after this change those fields can also override or remove Stage, Error and Next step by label. Add a one-line docstring update.
`pr_info/steps/step_1.md:71` — low — The "Failed comment fields" bullet does not say that the label merge applies only to Failed comments. `crashed_parts` is still appended as `[Stage, Error, *extra]` in `run_guarded._net` with no dedup, so a duplicate Stage would print twice. workflows.md:49 lists `failed_parts` and `crashed_parts` together, so readers may assume both merge the same way. One clause in the docs fixes this.
`pr_info/steps/step_1.md:104` — low — `test_no_fields_gives_todays_field_list` already passes before the change, because today's list is the same `[Stage, Error, Next step]`. That conflicts with the LLM prompt's "see them fail". Label it as a regression guard that is expected to pass from the start.
`pr_info/steps/step_2.md:11` — low — WHERE leaves out the `runtime.py` module docstring (lines 9–11, "Workflow scripts and their steps own none of this … never returns an exit code"). After the int rule, a script can return an exit code and so skip the success label and end line. Add one sentence about the int rule there.

**Decisions**:

tasks

- In pr_info/steps/step_1.md WHERE (around line 12), add the `WorkflowDefinition.failed_parts` attribute docstring in runtime.py (~line 47) to the files to change. Update that docstring in one line: the fields can also override or remove the Stage, Error and Next step fields by label.
- In pr_info/steps/step_1.md, in the 'Failed comment fields' bullet (~line 71), add a clause for the workflows.md docs: the label merge applies only to Failed comments. `crashed_parts` is still appended after [Stage, Error] with no dedup.
- In pr_info/steps/step_1.md (~line 104), mark `test_no_fields_gives_todays_field_list` as a regression guard that passes before the change. The 'see them fail' instruction must not apply to it.
- In pr_info/steps/step_2.md WHERE (~line 11), add the runtime.py module docstring (lines 9-11) to the files to change. Add one sentence there on the int-return rule: a script that returns an int exits with that code and skips the success label and end line.

**Changes**:

applied
applied
applied
applied
applied

## Round 2 — 2026-12-15

**Findings**:

`pr_info/steps/step_2.md:55` — low — All three `test_non_int_is_success` cases (`True`, `False`, `object()`) already take the success path in today's `_finish`, so these tests pass before the change. That conflicts with the LLM prompt's "see them fail" (`step_2.md:7`). Mark the test as a regression guard, as round 1 did for `test_no_fields_gives_todays_field_list` in step 1.

**Decisions**:

tasks

- In pr_info/steps/step_2.md (~line 55), mark `test_non_int_is_success` (cases True, False, object()) as a regression guard that already passes before the change. Exempt it from the 'see them fail' instruction at step_2.md:7, the same way step 1 exempts `test_no_fields_gives_todays_field_list`.

**Changes**:

applied
applied

## Round 3 — 2026-12-15

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
