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

## Round 2 — 2026-12-08

**Findings**:

`.claude/skills/epic_run/SKILL.md:43` — high — In list mode the watcher restarts only after a `RESULT:` line, a crash, a session resume (line 43) or a return to `main` (line 64). Some status changes move an issue onto a bot step without any of those: a lane's 01→02 or 01b→02 approval, the user approving 04→05 or 07→08 after a stop, a retry label set after a transient failure. Those issues never join the `--issues` watch list. If the list was empty, no watcher starts at all ("Watch list": empty list → don't start). The run then waits forever: an issue at a bot step also blocks the "Nothing left to run" stop. Decision 9 says "on each event … rebuild the list and restart", and `watch_list_mode.md:85` expects "restarts after the manager's own status writes". Fix: in list mode, rebuild the watch list on every event. Restart when the list differs from the running watcher's list, or after `RESULT:`, a crash or a resume. A `PR created` line on its own leaves the list unchanged, so the restart loop stays closed.
`.claude/skills/epic_run/SKILL.md:133` — medium — "Watching" gives the epic-mode restart triggers but no list-mode counterpart. The list-mode restart rules sit only in "Flow" (line 43) and "Branches" (line 64), so "Watching" no longer states when a list-mode watcher restarts. The issue asks for the restart rule to be scoped by mode under "Watching". Add a list-mode restart bullet next to the epic-mode one that points to the corrected trigger rule above.

**Decisions**:

tasks

- In .claude/skills/epic_run/SKILL.md (Flow, around line 43, and Branches, around line 64), replace the narrowed list-mode restart rule. On every event, rebuild the `--issues` watch list. Restart the watcher when the rebuilt list differs from the running watcher's list, or after a `RESULT:` line, a crash or a session resume; also start a watcher when the list goes from empty to non-empty. State that a `PR created` line alone leaves the list unchanged and so does not restart the watcher. This keeps the restart loop closed and also picks up issues moved onto a bot step by approvals (01→02, 01b→02, 04→05, 07→08) or retry labels.
- In .claude/skills/epic_run/SKILL.md "Watching" section (around line 133), add a list-mode restart bullet next to the epic-mode one. It should state the corrected list-mode trigger rule (rebuild on every event; restart when the list changed, or on `RESULT:`, crash or resume), or point to it.

**Changes**:

applied
applied
applied

## Round 3 — 2026-12-09

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
