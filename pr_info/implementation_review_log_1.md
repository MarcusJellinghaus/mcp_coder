# review-implementation review log 1

## Round 1 — 2026-12-08

**Findings**:

`.claude/skills/issue_analyse_supervisor/SKILL.md:61` — medium — Step 6 also loops on an unmeasured runtime question when the issue text did not change. In that case the updater's report lists no changed sections, so step 1 (`:45`) gives the analyst no section names. `issue-analyst.md:49` scopes the round only "if your launch prompt names changed sections", so the analyst falls back to a full "verify every factual claim" pass over the whole issue. That breaks decision 1 ("any analyst round after round 1 … checks only the sections changed") and costs a full round just to take one measurement. Fix: when no section changed, the launch prompt should say so explicitly and limit the round to the questions to measure.
`.claude/agents/issue-updater.md:60` — low — The report must list "the sections you changed (by heading)", but nothing says how to work that out when the updater writes the whole body, which is now the preferred way (`:42`). An updater that rewrites the full body may list every heading, and then the scoped follow-up round checks the whole issue again. Fix: say the list is the headings whose text differs between the base body file and the new body.

**Decisions**:

tasks

- In .claude/skills/issue_analyse_supervisor/SKILL.md (step 6 loop, around :61, and the step 1 launch prompt around :45), handle the case where the updater changed no sections: the analyst launch prompt must say explicitly that no sections changed and limit the round to measuring the listed runtime questions, with no full re-verification of the issue. Update .claude/agents/issue-analyst.md:49 to match: when the launch prompt says no sections changed, answer only the named questions and skip the full factual-claim pass.
- In .claude/agents/issue-updater.md:60, define 'the sections you changed (by heading)' as the headings whose text differs between the base body file and the new body. Do this especially for the case at :42 where the updater writes the whole body, so a full rewrite does not list every heading.

**Changes**:

applied
applied
applied

## Round 2 — 2026-12-08

**Findings**:

`.claude/skills/issue_analyse_supervisor/SKILL.md:59` — medium — An "unverified" marker can stay even after the analyst has confirmed the fact. The analyst's report (`.claude/agents/issue-analyst.md:66`, "Claim check") lists only claims that are wrong or stale, and `issue-analyst.md:49-54` never mentions "unverified" markers. So a supervisor-added fact that checks out never shows up in the report. The supervisor cannot tell "confirmed" apart from "not checked", and has nothing to tell the next updater, so the marker is never removed. This misses the acceptance criterion "the next updater removes the marker or fixes the fact". Fix: have the analyst report each "unverified"-marked claim in its scope as confirmed or wrong, and have the supervisor pass confirmed ones to the updater so it removes the marker.

**Decisions**:

tasks

- In .claude/agents/issue-analyst.md (scope rules around :49-54 and the 'Claim check' report section around :66), have the analyst check every claim marked 'unverified' that falls in its scope and report each one as confirmed or wrong, not only the wrong or stale ones. In .claude/skills/issue_analyse_supervisor/SKILL.md (around :59), have the supervisor pass confirmed 'unverified' claims to the next updater with an instruction to remove the marker, and pass wrong ones with an instruction to fix the fact.

**Changes**:

applied
applied

## Round 3 — 2026-12-08

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
