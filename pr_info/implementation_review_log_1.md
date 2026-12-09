# review-implementation review log 1

## Round 1 — 2026-12-09

**Findings**:

`src/mcp_coder/workflows/review/gates.py:112` — medium — `check_ci_proven_gate` uses the decorator form, so its phase logs `status=ok` even when it blocks the review with `ci` or `ci_unknown` and fails the workflow. The issue's status rule says a workflow's own phase should be `error` when its outcome fails the workflow. The sibling `open_tasks_gate` already follows that rule through `phase.fail()`. Switch to a `with log_phase("ci_proven_gate") as phase:` block that calls `phase.fail()` on a blocking result, or list the gate in the README's "decorator phases log ok" note.

**Decisions**:

tasks

- In src/mcp_coder/workflows/review/gates.py (around line 112), replace the decorator form on check_ci_proven_gate with a `with log_phase("ci_proven_gate") as phase:` block, and call `phase.fail()` when the gate returns a blocking result (`ci` or `ci_unknown`), mirroring open_tasks_gate. Add or extend a unit test asserting the ci_proven_gate phase logs status=error when the gate blocks and status=ok when it passes.

**Changes**:

applied
applied

## Round 2 — 2026-12-09

**Findings**:

`src/mcp_coder/workflows/review/steps.py:168` — medium — The `after_steps` `with log_phase("after_steps")` block never calls `phase.fail()`. Its failure returns therefore log `status=ok`: `"rebase"` (needs-human), `"branch_moved"`, the swallowed CI-gate exception (`timeout`/`auth`/`mcp_unavailable`/`general`, line 206), and the terminal `"ci"` on the dismiss gate. This breaks the issue's rule that a workflow's own phase is `error` when its outcome fails the workflow, and the same rule was already applied to `open_tasks_gate` and `ci_proven_gate`. Fix: call `phase.fail()` on those returns, but not on a mid-loop `"ci"` (`is_dismiss=False`), which is only a finding. Then add a `caplog` test in `tests/workflows/review/test_phase_lines.py` asserting `status=error` for a blocking after-steps result.

**Decisions**:

tasks

- In src/mcp_coder/workflows/review/steps.py (the `with log_phase("after_steps") as phase:` block around line 168), call `phase.fail()` before every return that fails the workflow: the `"rebase"` needs-human return, the `"branch_moved"` return, the swallowed CI-gate exception path (timeout/auth/mcp_unavailable/general, around line 206), and the terminal `"ci"` return on the dismiss gate (`is_dismiss=True`). Do NOT call `phase.fail()` for a mid-loop `"ci"` result (`is_dismiss=False`), which is only a finding. Add a caplog test in tests/workflows/review/test_phase_lines.py asserting the after_steps phase line logs status=error for a blocking after-steps result, and status=ok for a mid-loop `"ci"` finding.

**Changes**:

applied
applied

## Round 3 — 2026-12-09

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
