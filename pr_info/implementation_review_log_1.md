# review-implementation review log 1

## Round 1 — 2027-01-01

**Findings**:

src/mcp_coder/hub/core/cycles/launch_bot.py:308 — low — `_track_pickup` does not exclude issues skipped by the new running-build guard, so an issue that kept its trigger label after a failed update counts as waiting and can raise the hub's "waiting" warning after 10 min while its build is running.

**Decisions**:

tasks

- In src/mcp_coder/hub/core/cycles/launch_bot.py (around line 308), make `_track_pickup` exclude issues skipped by the running-build guard, so an issue whose step already runs in Jenkins (trigger label kept after a failed label update) is not counted as waiting and does not raise the hub's "waiting" warning. Add a test covering this case: a guard-skipped issue raises no warning after the 10 min threshold.

**Changes**:

applied
applied

## Round 2 — 2027-01-01

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
