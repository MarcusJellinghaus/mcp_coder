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
