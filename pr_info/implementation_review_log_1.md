# review-implementation review log 1

## Round 1 — 2026-12-08

**Findings**:

`.claude/skills/epic_run/SKILL.md:43` — high — The list-mode rule "On each event … restart the watcher if it isn't empty" also fires on the follower's `<entry> PR created` line, which counts as an event (line 123). A new watcher prints `PR created` again on its first read of each `status-10` entry (`src/mcp_coder/jenkins_tools/watch.py:396-397`). That event triggers another restart, so any list with a `status-10` entry restarts the watcher in an endless loop. Fix: limit the list-mode restart to `RESULT:` lines, as `watch_list_mode.md` "Watch list" does, plus crash, resume and return to `main`; or at least exclude the `PR created` line.
`.claude/skills/epic_run/SKILL.md:16` — low — The skill says an epic number and `--issues` exclude each other, but not what to do when both are passed or the `--issues` list is empty. The plan's algorithm says "both → tell the user, stop"; the skill text leaves this out.
`.claude/skills/epic_run/SKILL.md:173` — low — "The key never changes on … a re-ordered resume" can't hold if the re-ordered list starts with a different entry: that gives a different run key, and the old journal is not found. Limit the claim to re-orders that keep the first entry, or say that the first entry decides which journal is found.

**Decisions**:

tasks

- In .claude/skills/epic_run/SKILL.md (around line 43), narrow the list-mode watcher-restart rule so it does not fire on the follower's `<entry> PR created` line: restart only on `RESULT:` lines (matching `watch_list_mode.md` "Watch list"), plus crash, resume and return to `main`. State explicitly that `PR created` events do not trigger a restart, which prevents the endless restart loop for lists that contain a `status-10` entry.
- In .claude/skills/epic_run/SKILL.md (around line 16), add the plan's rule for invalid invocations: if both an epic number and `--issues` are passed, or the `--issues` list is empty, tell the user and stop.
- In .claude/skills/epic_run/SKILL.md (around line 173), correct the claim that the run key never changes on a re-ordered resume. Say that the first entry of the list determines the run key and therefore which journal is found, so the key stays the same only for re-orders that keep the same first entry.

**Changes**:

applied
applied
applied
applied
