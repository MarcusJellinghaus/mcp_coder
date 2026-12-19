# review-plan review log 1

## Round 1 — 2026-12-19

**Findings**:

`pr_info/steps/step_6.md:38` — low — `analyse_issue` gets a separate `auto_approve` flag, but step 2 already picks `ANALYSE_ISSUE_AUTO` from that same flag, so the mode lives in two places that could disagree. Derive it from `run.definition` instead (KISS, one source of truth).
`pr_info/steps/step_6.md:47` — low — Only `get_comments_or_raise` is mapped to None → `11q`. `IssueManager(...)` is created outside that guard, so if it raises, the run aborts to `11f` after the body was written. The issue says a failed second read must give `11q`, not an abort; put the manager creation inside the same guard.
`pr_info/steps/step_9.md:29` — low — `docs/cli-reference.md` is already at 729 lines and this row adds four items (option, statuses, dispatched workflow, generated files). The 750-line check could fail here, but the step only names `docs/repository-setup/github.md` as near the limit; name this file too.

**Decisions**:

tasks

- In pr_info/steps/step_6.md (around line 38), remove the separate `auto_approve` flag passed to `analyse_issue`; derive the auto-approve mode from `run.definition` (the same source step 2 uses to pick `ANALYSE_ISSUE_AUTO`) so the mode has a single source of truth.
- In pr_info/steps/step_6.md (around line 47), move the `IssueManager(...)` creation inside the same guard as `get_comments_or_raise`, so a failure in either during the second read maps to None → status `11q` rather than aborting to `11f`; state in the step's tests that a raising `IssueManager` constructor yields `11q`.

**Changes**:

applied
applied
applied

## Round 2 — 2026-12-19

**Findings**:

`pr_info/steps/step_7.md:15` — high — Step 7 leaves a failing test that the step doesn't list. `tests/workflows/coordinator/test_core_dispatch.py::TestDispatchWorkflowSilentFallthroughGuard::test_each_workflow_dispatches_its_verb` runs once per `WORKFLOW_MAPPING` entry and asserts that the command contains `mcp-coder --log-level INFO {workflow} `. For `analyse-issue-auto` the command is `analyse-issue {issue_number} --auto-approve`, so the assert fails. Add the file to WHERE and Tests first, and adapt the assert (the CLI command can differ from the workflow name), keeping the check that the build label ends with `analyse-issue-auto`.
`pr_info/steps/step_6.md:55` — medium — `is_epic` lowercases only the issue's labels, then looks them up in `get_epic_label_names(config)`. That list has the name as written (`"Epic"`), so a real Epic would pass and get approved. Lowercase both sides, or use `ignore_labels_by_name(config)[label.lower()].epic`; the test at line 100 would otherwise fail against this spec.

**Decisions**:

tasks

- In pr_info/steps/step_7.md, add tests/workflows/coordinator/test_core_dispatch.py to WHERE and to the Tests-first list: adapt TestDispatchWorkflowSilentFallthroughGuard::test_each_workflow_dispatches_its_verb so it accepts a CLI verb that differs from the workflow name (e.g. `analyse-issue {issue_number} --auto-approve` for `analyse-issue-auto`), and keep the check that the build label ends with `analyse-issue-auto`.
- In pr_info/steps/step_6.md (around line 55), make the `is_epic` check case-insensitive on both sides: lowercase the configured epic label names from `get_epic_label_names(config)` as well as the issue's labels, or use `ignore_labels_by_name(config)[label.lower()].epic`. A label written `"Epic"` must then be detected, so the test at line 100 passes against the spec.

**Changes**:

applied
applied
applied

## Round 3 — 2026-12-19

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
