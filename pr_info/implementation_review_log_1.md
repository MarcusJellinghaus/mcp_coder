# review-implementation review log 1

## Round 1 — 2026-12-01

**Findings**:

tools/jenkins_watch.py:204 — medium — `listed` moves forward as soon as `get_recent_builds` succeeds, before that listing has been checked. If `stalled_build(current)` (line 439) then raises `JenkinsError`, `poll()` never runs and `previous` stays stale. A later `jenkins-error`, `heartbeat` or `idle` result still carries the new `listed`. The skill's restart with `--since <listed>` then never sees builds that finished between the last checked listing and `listed`, so a failure can be missed. Fix: update `listed` together with `previous = current` (and after the look-back's listing), not inside `list_builds`.
tests/tools/test_jenkins_watch_since.py:479 — medium — No test covers a listing that succeeds and is then dropped because `stalled_build` raises before `poll()`. The `jenkins-error` tests only cover a failing `get_recent_builds`, so the case above goes undetected.
.claude/skills/jenkins_watch/SKILL.md:44 — low — The start-check text ("prints the running builds, else the newest build … exits at once with `problem`") was not updated for `--since`. With `--since`, the look-back replaces that check and ends with `unresolved` instead.

**Decisions**:

tasks

- In tools/jenkins_watch.py, stop advancing `listed` inside `list_builds` (around line 204) as soon as `get_recent_builds` succeeds. Advance it only once that listing has been fully processed: together with `previous = current` after `poll()` runs, and after the `--since` look-back has handled its listing. If `stalled_build(current)` (around line 439) raises `JenkinsError`, a later `jenkins-error`, `heartbeat` or `idle` result must still carry the previous `listed`.
- In tests/tools/test_jenkins_watch_since.py, add a test where `get_recent_builds` succeeds and `stalled_build` then raises `JenkinsError` before `poll()`. Assert that the emitted result (e.g. `jenkins-error`) carries the `listed` value from before that listing, not the new one.
- In .claude/skills/jenkins_watch/SKILL.md (around line 44), update the start-check text for `--since`. With `--since`, the look-back replaces the start check (running builds or newest build, exit with `problem`) and ends with `unresolved` instead.

**Changes**:

applied
applied
applied
applied

## Round 2 — 2026-12-01

**Findings**:

`tools/jenkins_watch.py:219` — low — `listed` is printed as `HH:MM:SS`, which drops the fraction of a second, and `_in_window` (`tools/jenkins_watch_since.py:77`) keeps builds with `end >= start`. So a build reported as `problem`/`your-turn` that ended in the same second as the listing was asked for (or during the listing call) falls inside the next `--since <listed>` window. It then gets reported a second time as `unresolved`. That breaks the skill's promise (`.claude/skills/jenkins_watch/SKILL.md:39`) that "a reported build ended before `listed`, so it isn't reported again". The impact is a duplicate analysis, not a missed failure. Either soften the skill text or accept and document it next to the issue's "Same-poll finish" decision.

**Decisions**:

tasks

- In .claude/skills/jenkins_watch/SKILL.md (around line 39), soften the promise that "a reported build ended before `listed`, so it isn't reported again". `listed` is printed at whole-second precision (`HH:MM:SS`) and `_in_window` keeps builds with `end >= start`. So a build that ended in the same second as the listing, or during the listing call, can be reported again as `unresolved` after a restart with `--since <listed>`. Say that this can cause a duplicate analysis but never a missed failure, next to the existing "Same-poll finish" note if the skill has one.

**Changes**:

applied
applied

## Round 3 — 2026-12-01

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
