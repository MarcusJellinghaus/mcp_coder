# review-plan review log 1

## Round 1 — 2026-12-20

**Findings**:

`pr_info/steps/step_2.md:76` — low — The `test_junit_warning` cases never call `verify(..., action="check")` on a config that also has an `exit-code` test step. That is the real path: `_verify_actions` calls `verify()` once per action. The acceptance line "none for non-test actions" is only checked through a check-only config. Add a case such as `{"check": {"quick": [_LINT]}, "test": {"quick": [_UNIT]}}` with `action="check"` → `[VerifyItem(name="command", status="ok")]`.

`pr_info/steps/step_2.md:86` — low — "Don't assert where the `command [OK]` row ends up" goes against the issue's Constraints, which say render tests should expect the move to the `format` / `check` groups. Either assert that `command [OK]` is no longer directly under the Toolkit row, or say in the summary why the plan departs from the issue here.

**Decisions**:

tasks

- In pr_info/steps/step_2.md (around line 76), add a `test_junit_warning` case that calls `verify(..., action="check")` on a config that also has an exit-code test step, e.g. `{"check": {"quick": [_LINT]}, "test": {"quick": [_UNIT]}}`, and expects `[VerifyItem(name="command", status="ok")]`. This tests the 'none for non-test actions' acceptance line on the path `_verify_actions` really takes.
- In pr_info/steps/step_2.md (around line 86), replace the 'Don't assert where the `command [OK]` row ends up' instruction. Follow the issue's Constraints: the render test should assert that the `command [OK]` row moves under the `format` / `check` groups and is no longer directly under the Toolkit row.

**Changes**:

applied
applied
applied

## Round 2 — 2026-12-20

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
