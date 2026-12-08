# review-implementation review log 2

## Round 1 — 2026-12-08

**Findings**:

`.claude/skills/epic_run/SKILL.md:46` — medium — A sub-issue now waits at `status-01b` until `blocked_by_open` is 0. A blocker that merged into a non-default base stays open at `status-99:merged`, and the skill already counts it as finished. Its dependant then never gets released, and no stop covers this case. The run waits for an event that never comes, never reaches "End", and never tells the user. The old text handled this case ("An open predecessor at `status-99:merged` passes too"). Add a stop: "blocker finished at `status-99:merged` but still open → ask the user to close it".

**Decisions**:

tasks

- In .claude/skills/epic_run/SKILL.md around line 46, cover the case where a sub-issue waits at status-01b for `blocked_by_open` to reach 0 while a blocker sits at status-99:merged but is still open (it merged into a non-default base). The run already counts that blocker as finished, but its dependant is never released and the run never ends. Add an explicit stop for this case: when every open blocker of a waiting sub-issue is at status-99:merged, stop and ask the user to close that blocker. Do not wait for it to close by itself. Also add the condition to the stop list so the run cannot hang without telling the user.

**Changes**:

applied
applied
