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

## Round 2 — 2026-12-08

**Findings**:

`.claude/skills/epic_run/SKILL.md:39` — medium — If an unheld sub-issue is natively blocked by a held sub-issue, or by a blocker that nothing in the run moves forward, it stays at `status-01b` forever. The watch list can then be empty, so no event ever arrives, and "End" ("every unheld sub-issue finished") is never reached. No stop covers this case, so the run waits without telling the user. The old strict series could not hit this because the predecessor was always being worked on. Fix: add a stop for when no lane, branch step or watch entry is left but unheld sub-issues are unfinished: report the waiting sub-issues and their blockers.
`.claude/skills/epic_run/SKILL.md:37` — low — The rule for a pending branch step against lanes is written in full twice, here and in "Branches" (`:59`), although the plan says "Each rule is written once". The two copies have already drifted: the parked-lane-resume clause added in the last review round is only at `:59`. Fix: keep the rule in "Branches" and point to it from `:37`.
`.claude/skills/epic_run/SKILL.md:47` — low — "Every open blocker of a waiting `status-01b` sub-issue is at `status-99:merged`" is also true when there is no open blocker at all, i.e. for a released sub-issue. It should say "at least one open blocker, and all of them at `status-99:merged`", here and in the matching stop at `:99`.

**Decisions**:

tasks

- In .claude/skills/epic_run/SKILL.md around line 39 and in the stop list, add a stop for the case where no active lane, pending branch step or watch entry is left but unheld sub-issues are still unfinished (for example, one is natively blocked by a held sub-issue, or by a blocker the run does not move forward). The stop reports each waiting sub-issue with its open blockers and asks the user how to proceed.
- In .claude/skills/epic_run/SKILL.md, keep the full rule for how a pending branch step interacts with lanes only in the "Branches" section (around line 59), including the parked-lane-resume clause. Replace the duplicate text at line 37 with a short pointer to that section.
- In .claude/skills/epic_run/SKILL.md at line 47 and in the matching stop around line 99, reword the condition to "the waiting status-01b sub-issue has at least one open blocker, and every open blocker is at status-99:merged". Without "at least one", the condition is also true for a released sub-issue that has no blockers.

**Changes**:

applied
applied
applied
applied

## Round 3 — 2026-12-08

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
