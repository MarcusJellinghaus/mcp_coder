# review-implementation review log 1

## Round 1 — 2026-12-08

**Findings**:

`.claude/skills/epic_run/SKILL.md:64` — medium — The base-update check stops the run whenever `git status --branch` does not show the base branch. The manager's own branch steps (clear-cut fix, failure-label step, `status-17f-tasks`, PR triage) leave the checkout on an issue branch, and a `merge-pr` background task can finish during one of them. The resulting "After a merge" → base update then becomes a false "Branch state" stop. Line 65 only exempts another agent's branch work, and it does not say whether the update waits or stops. Fix: defer the update until the step has returned to `main`.

`.claude/skills/epic_run/SKILL.md:48` — low — The final-round precondition sends a closed blocker without a merged PR to "Unexpected state". The "Merged-PR lookup" it calls says "Nothing found → ask once" (line 72). That gives one case two different outcomes; one rule should own it.

**Decisions**:

tasks

- In .claude/skills/epic_run/SKILL.md around lines 64-65, make the post-merge base update wait while the manager's own branch step is running (clear-cut fix, failure-label step, status-17f-tasks, PR triage) instead of hitting the 'Branch state' stop. Say that the update runs once the step is back on main. Also say plainly whether a merge that finishes during another agent's branch work waits or stops the run.
- In .claude/skills/epic_run/SKILL.md, give one rule ownership of the 'closed blocker with no merged PR' case. Either have the final-round precondition (line 48) defer to the Merged-PR lookup's 'Nothing found → ask once' (line 72), or have the lookup point to the 'Unexpected state' outcome. Whichever you choose, both places must give the same outcome.

**Changes**:

applied
applied
applied

## Round 2 — 2026-12-08

**Findings**:

The review found one high and one medium issue in `.claude/skills/epic_run/SKILL.md`. The deployed-prose and skill tests pass: 30 of 30.

.claude/skills/epic_run/SKILL.md:46 — high — The final-round "When" rule treats an open blocker at `status-99:merged` as resolved. The issue says a sub-issue is released only when `blocked_by_open` is 0. The park gate moves any `status-02` issue with an open native blocker back to `status-01b` (`src/mcp_coder/workflows/coordinator/park.py:78`). So approving 01b→02 while that blocker is still open gets the issue parked again, and the picker re-analyses it in a loop. Release must stay `blocked_by_open` == 0.

.claude/skills/epic_run/SKILL.md:58 — medium — A lane parked on an unanswered question doesn't count, so a branch step may move the shared checkout to an issue branch. When the user answers, that parked lane resumes and starts its updater or analyst. "No new lane starts while the checkout is on an issue branch" does not cover a lane that resumes, so its agents can read the wrong branch. Resuming a parked lane should also wait until the checkout is back on `main`.

**Decisions**:

tasks

- In .claude/skills/epic_run/SKILL.md around line 46, change the final-round 'When' rule so a sub-issue is released only when blocked_by_open == 0. Do not treat an open blocker at status-99:merged as resolved. While any native blocker is still open, do not approve status-01b → status-02, because the park gate in src/mcp_coder/workflows/coordinator/park.py:78 would park the issue again and the picker would re-analyse it in a loop.
- In .claude/skills/epic_run/SKILL.md around line 58, extend the rule 'no new lane starts while the checkout is on an issue branch' to cover parked lanes that resume. When the user answers, a lane parked on an unanswered question must wait until the shared checkout is back on main before it starts its updater or analyst.

**Changes**:

applied
applied
applied
