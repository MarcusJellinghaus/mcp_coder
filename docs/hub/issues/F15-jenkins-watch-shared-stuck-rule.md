<!--
title: Jenkins watch: use the hub's label / Jenkins rule function for "stuck"
repo: MarcusJellinghaus/mcp_coder
labels: [Jenkins, Jenkins watcher, enhancement]
step: F15
depends_on: [F2]
blocks: []
-->

**Blocked by** {{F2}}. Part of epic {{EPIC}} (step F15).

## Purpose

Jenkins watch calls a bot label stuck after `COORDINATOR_IDLE_MINUTES` (10 min) without a label change or build start, also for `bot_pickup` labels that are simply waiting. The hub (F2) decides "stuck" with the D-05 rules M1–M3. After this issue Jenkins watch and the hub say "stuck" for the same reasons. F15 changes Jenkins watch only; the hub's release does not wait for it.

**Behaviour change (stated):** `RESULT: stuck` changes meaning. Reason: one stuck rule for hub and watch (D-05); the 10-min idle rule fires too late for a crash and wrongly for a waiting `bot_pickup` label.

## Scope

- Reuse F2's rule function (`jenkins_operations`) in `jenkins_tools/watch.py` in place of the stuck check for bot labels (`COORDINATOR_IDLE_MINUTES` with `timeout_result`'s "stuck" branch); new: `Entry.last_active` becomes "label first seen", queued builds come from G5's queue items.
- `RESULT: stuck <label>` then means: M1–M3 fired (reason appended). A waiting `bot_pickup` label no longer ends the watch as stuck; it prints the wait reason, and `--idle` applies.
- **`bots_follow_up` labels (status-10) keep today's behaviour.** The rule function covers bot labels only; status-10 waits on a human review, not on Jenkins. In `--issue` mode the watch still ends with `RESULT: your-turn status-10:pr-created` after 10 min without a label change (today's `timeout_result`; the constant stays for this case only, renamed e.g. `FOLLOW_UP_IDLE_MINUTES`); in list mode it still never times out and ends at its PR (`watch_prs`). No reason to change either.
- Update that meaning in the `watch.py` docstring, `.claude/skills/jenkins_watch/SKILL.md` (RESULT table), `.claude/skills/epic_run/watch_list_mode.md` and the affected `tests/jenkins_tools/` cases.
- Settle in analysis: M2 / M3 need the step's busy label from `WORKFLOW_MAPPING` (`workflows/coordinator` after G1), which `jenkins_tools` may not import in `tach.toml` today. Either add the tach edge, or the watch passes no busy label and gets M1 only.

## Requirements covered

- R-33 (Jenkins-watch logic shared with the hub), D-05 (one rule function).

## Out of scope

- The rule function itself, the hub's mismatch contributor: F2.
- Any other watch output or CLI change.

## Acceptance criteria

- [ ] The watch's stuck verdict for bot labels comes from F2's rule function; no idle timer decides "stuck" any more.
- [ ] `bots_follow_up` labels behave as today: your-turn after 10 min in `--issue` mode, no timeout in list mode (existing tests unchanged).
- [ ] A waiting `bot_pickup` label does not end the watch as stuck.
- [ ] `RESULT: stuck` documented with the new meaning in `watch.py` and both skills; `tests/jenkins_tools/` updated.
- [ ] tach, lint-imports, pylint, mypy, pytest pass.

## Decisions

- D-05 (decided): one rule function; Jenkins watch uses it.

## Dependencies / references

- Read first: docs/hub/open-decisions.md (D-05), F2's mismatch rules table.
- Code: `jenkins_tools/watch.py` (stuck check), `jenkins_tools/watch_labels.py` (`timeout_result`), `jenkins_tools/watch_issues.py` (`Entry`).
- Epic {{EPIC}}; depends on {{F2}}.
