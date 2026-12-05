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

Jenkins watch calls a bot label stuck after `COORDINATOR_IDLE_MINUTES` (10 min) without a label change or build start, also for `bot_pickup` labels that are simply waiting. The hub (F2) decides "stuck" with the D-05 rules M1–M3. After this issue Jenkins watch and the hub say "stuck" for the same reasons.

**Behaviour change (stated):** `RESULT: stuck` changes meaning. Reason: one stuck rule for hub and watch (D-05); the 10-min idle rule fires too late for a crash and wrongly for a waiting `bot_pickup` label.

## Scope

- Reuse F2's rule function (`jenkins_operations`) in `jenkins_tools/watch.py` in place of the stuck check (`COORDINATOR_IDLE_MINUTES`, `timeout_result`); new: `Entry.last_active` becomes "label first seen", queued builds come from G5's queue items.
- `RESULT: stuck <label>` then means: M1–M3 fired (reason appended). A waiting `bot_pickup` label no longer ends the watch as stuck; it prints the wait reason, and `--idle` applies.
- Update that meaning in the `watch.py` docstring, `.claude/skills/jenkins_watch/SKILL.md` (RESULT table), `.claude/skills/epic_run/watch_list_mode.md` and the affected `tests/jenkins_tools/` cases.
- Settle in analysis: M2 / M3 need the step's busy label from `WORKFLOW_MAPPING` (`workflows/coordinator` after G1), which `jenkins_tools` may not import in `tach.toml` today. Either add the tach edge, or the watch passes no busy label and gets M1 only.

## Requirements covered

- R-33 (Jenkins-watch logic shared with the hub), D-05 (one rule function).

## Out of scope

- The rule function itself, the hub's mismatch contributor: F2.
- Any other watch output or CLI change.

## Acceptance criteria

- [ ] No `COORDINATOR_IDLE_MINUTES` left; the watch's stuck verdict comes from F2's rule function.
- [ ] A waiting `bot_pickup` label does not end the watch as stuck.
- [ ] `RESULT: stuck` documented with the new meaning in `watch.py` and both skills; `tests/jenkins_tools/` updated.
- [ ] tach, lint-imports, pylint, mypy, pytest pass.

## Decisions

- D-05 (decided): one rule function; Jenkins watch uses it.

## Dependencies / references

- Read first: docs/hub/open-decisions.md (D-05), F2's mismatch rules table.
- Code: `jenkins_tools/watch.py` (stuck check), `jenkins_tools/watch_labels.py` (`timeout_result`), `jenkins_tools/watch_issues.py` (`Entry`).
- Epic {{EPIC}}; depends on {{F2}}.
