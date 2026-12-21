# review-implementation review log 1

## Round 1 — 2026-12-21

**Findings**:

`src/mcp_coder/hub/core/watch/epic_watch.py:359` — low — The rule that holds an unnamed running build covers only `_build_lines` and `_baseline`. `_heartbeat` (and `_stalled`) still walk every running build of the entry, unnamed ones included. A build that waits longer than `--report` for an agent can therefore print `still running  #4665  #4665` plus `EVENT: heartbeat` before its `running` line ever appears, which goes against the acceptance item "`running` lines name the issue". Skip unnamed builds there too (`named(build)`), or record in WC-96 that the heartbeat and stalled lines are out of scope.

**Decisions**:

tasks

- In src/mcp_coder/hub/core/watch/epic_watch.py (around line 359), apply the same unnamed-build hold used for `_build_lines` and `_baseline` to `_heartbeat` and `_stalled`: skip running builds where `named(build)` is false. A build still waiting for an agent must then print no `still running`, `EVENT: heartbeat` or stalled line before its `running` line names the issue. Add a unit test where an unnamed build runs past the `--report` interval and assert that no heartbeat or stalled output names it until it is named.

**Changes**:

applied
applied

## Round 2 — 2026-12-21

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
