# review-plan review log 1

## Round 1 — 2026-12-14

**Findings**:

`pr_info/steps/step_3.md:35` — medium — The added Failures sentence ("A denied extra call: don't retry it; in a `merge`, still end your turn with `waiting: <log path>`") doesn't say it applies only before the completion notice. If an extra call is denied after the notice has resumed the operator, this rule tells it to end the turn with `waiting:` again instead of reading the log and reporting. Its final message then starts with `waiting:`, and the skill rule at step_3.md:43 treats it as interim, so the parent keeps waiting for a report that never arrives. Fix: limit the rule to "before the completion notice", and after the notice always go on to `read_file` and the final report.
`pr_info/steps/step_2.md:27` — low — The new `test_decide_denies` only reuses the existing Bash cases ("no new cases", also summary.md:40). It leaves out the command that actually got through in the incident, `echo waiting`, which plain permission handling auto-accepts as read-only. One extra parametrize entry (`_bash("echo waiting")`) would pin the regression this issue fixes.

**Decisions**:

tasks

- In pr_info/steps/step_3.md:35, limit the Failures sentence about a denied extra call to before the completion notice (e.g. "A denied extra call before the completion notice: don't retry it; in a `merge`, still end your turn with `waiting: <log path>`"). Add that after the completion notice the operator always goes on to `read_file` the log and send the final report, never another `waiting:` message.
- In pr_info/steps/step_2.md:27 (and the matching 'no new cases' note in summary.md:40), add a `_bash("echo waiting")` parametrize entry to the planned `test_decide_denies` cases. This covers the read-only command that got through in the incident.

**Changes**:

applied
applied
applied

## Round 2 — 2026-12-14

**Findings**:

`pr_info/steps/summary.md:39` — medium — The summary says "`decide` changes only its final return". That contradicts step_2.md:60-67, whose algorithm also changes the early `if not isinstance(tool_input, dict): return None` branch. Without that change, malformed Bash payloads such as `{"tool_name": "Bash", "tool_input": "…"}` would still abstain, against the issue's "malformed Bash payloads included". Fix: reword it to say `decide` returns `DENY` for every Bash payload that doesn't match, the non-dict `tool_input` branch included.
`pr_info/steps/step_3.md:57` — low — The plan keeps the skill's "Operator" rule ("A report that the call prompted, was refused or failed → a stop", SKILL.md:58) unchanged. An operator report that mentions a denied extra call can then be read as a stop, even though the agent's Failures rule now covers only the operation's own call. Fix: change it to "the operation's own call", or have the agent body leave a denied extra call out of its report.

**Decisions**:

tasks

- In pr_info/steps/summary.md:39, replace "`decide` changes only its final return" with wording that matches step_2.md:60-67. It should say that `decide` returns `DENY` for every Bash payload that doesn't match the allowed command, including the early non-dict `tool_input` branch that currently returns None.
- In pr_info/steps/step_3.md:57, update the planned SKILL.md "Operator" rule so that only the operation's own call counts as a stop when it prompted, was refused or failed. Change it to "A report that the operation's own call prompted, was refused or failed → a stop", so a denied extra call that the operator mentions is not read as a stop.

**Changes**:

applied
applied
applied

## Round 3 — 2026-12-14

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
