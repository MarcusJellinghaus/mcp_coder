# review-implementation review log 1

## Round 1 — 2026-12-15

**Findings**:

`src/mcp_coder/hub/core/sources/jenkins.py:283` — medium — `_log_checked` passes every running build of an issue to `LogGrowth.update`, but `_tail_of` (`jenkins.py:550`) publishes only the tail of the newest running build. Any older running build of the same issue still costs one console read per check, and its tail is thrown away. If that older build hangs (for example, it was left running after a newer build was started), it is never flagged. Either check only the newest running build of each issue, the one in `JenkinsPart.running`, or show the tail and attention of the other running builds as well.

**Decisions**:

tasks

- In src/mcp_coder/hub/core/sources/jenkins.py `_log_checked` (~line 283), pass only the newest running build of each issue (the one stored in `JenkinsPart.running`) to `LogGrowth.update`, so the build whose console log is read is the same one whose tail `_tail_of` (~line 550) publishes. Older running builds of the same issue then cost no console read. Add a unit test: an issue with two running builds triggers a console read only for the newest one, and the quiet flag and tail both come from that build.

**Changes**:

applied
applied

## Round 2 — 2026-12-15

**Findings**:

Review finished: no correctness bugs, requirement gaps or missing tests found in the round-2 diff.

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
