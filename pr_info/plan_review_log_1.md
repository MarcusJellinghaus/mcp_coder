# review-plan review log 1

## Round 1 — 2026-12-04

**Findings**:

`pr_info/steps/step_4.md:11` — low — The `LABEL_CHANGE` tests go into a new `tests/workflow_utils/test_label_change_pattern.py`, but `tests/workflow_utils/test_label_transitions.py` already covers the module that defines the pattern. The planning principles ask for tests at the module's matching path; put them in the existing file, or say why they need a separate one.
`pr_info/steps/step_4.md:32` — low — Swapping `{LABEL_CHANGE.pattern}` into the `decision` regex makes the match stricter. It now needs text after `label: ` (with `$`), and a non-space token after `to `. The step's tests only check the `change`/`status` groups. Add a `scan_log` test showing that both emitter lines are still classified as `decision`.
`pr_info/steps/step_8.md:17` — low — Step 8 deletes `tools/jenkins_watch_labels.py`, but the module docstring of `tools/jenkins_watch.py` (line 11, "see tools/jenkins_watch_labels.py") is only fixed by step 9's final search. Update that reference in step 8's edit of `tools/jenkins_watch.py`.

**Decisions**:

tasks

- In pr_info/steps/step_4.md (around line 11), put the LABEL_CHANGE tests in the existing tests/workflow_utils/test_label_transitions.py, which matches the module that defines the pattern. Drop the new tests/workflow_utils/test_label_change_pattern.py file.
- In pr_info/steps/step_4.md (around line 32), add a scan_log test. Feed it both emitter lines exactly as they are written today, and assert that each one is still classified as `decision` after `{LABEL_CHANGE.pattern}` goes into the `decision` regex. This covers the stricter matching: the regex now needs text after `label: ` and a non-space token after `to `.

**Changes**:

applied
applied
applied
