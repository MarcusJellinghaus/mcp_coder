<!--
title: Hub: analysed-awaiting-blocker rows — show the hold, test the park → re-analyse loop
repo: MarcusJellinghaus/mcp_coder
labels: [enhancement, vscodeclaude]
step: F13
depends_on: [F1, F4, F5, S1]
blocks: []
-->

**Blocked by** {{F1}}, {{F4}}, {{F5}}, {{S1}}. Part of epic {{EPIC}} (step F13).

## Purpose

S1 parks an issue analysed while held at `status-01b:analysed-awaiting-blocker`; F4's dispatch gate parks a held `status-02` issue there too. Reopening needs no new code: when the last hold ends, vscodeclaude eligibility picks the issue up and its `commands` open a session with `/issue_analyse_supervisor`. After this issue the hub shows parked issues calmly as "waiting on #N" with the hold reason, and an end-to-end test proves the loop park → wait → re-analyse → approve.

## Scope

- **Assessment contributor** `hub/core/assess/awaiting_blocker.py`, registered in `assess_row()` after F5's blocking contributor:
  - `status-01b` (by `internal_id`, D-09) and held → attention none, Next Action "waiting on #N (repo)" (or the ignore label's name), why-line "analysed while blocked; re-analyse when #N closes" plus each hold reason from F5. Not counted as "waiting on me" in the priority sort (R-23).
  - `status-01b` and not held → human row "re-analyse", priority "waiting on me"; F1's Launch interactive opens the session with the label's `commands` (no new launch path).
- **Blocker state** from MW1's `blocked_by` refs (with state) via F5's work groups, including cross-repo blockers. A blocker closed as not planned releases the hold like a merged one (existing `ignore_reason()` behaviour).
- **Freshness**: link changes don't move `updated_at`; the cache re-reads issues with open blockers on each incremental refresh (mcp-workspace `cache_dependencies.py`). F7's quick refresh of the blocker or the blocked row speeds it up.
- One log line when a `status-01b` issue is released (last hold ended).
- **End-to-end test** of the loop with fakes for GitHub and the session launcher: held issue approved → 01b (S1); held `status-02` → 01b by the gate (F4); blocker closes → eligible, session starts with `/issue_analyse_supervisor` (F1); approval → 02 → dispatched (F4). Close gaps found.

## Requirements covered

- R-106 (part 2) hub display of parked issues and the verified release path.

## Out of scope

- The label, its placement (D-09), approval setting 01b: S1.
- The dispatch gate: F4.
- Hold reasons, blocked-by tooltip and work-group tree: F5.
- Notifications on the transition: F11 covers red rows only; a "needs me" notification for this case is not planned.

## Acceptance criteria

- [ ] A held `status-01b` issue shows no attention colour, Next Action "waiting on #N" with the hold reason, and gets no session.
- [ ] Closing the blocker (same repo or another configured repo) turns the row into "re-analyse" within one incremental refresh, or at once after a quick refresh.
- [ ] With Launch interactive on, a session opens with `/issue_analyse_supervisor`; an existing session folder is reused.
- [ ] End-to-end test of park → wait → re-analyse → approve passes, for both entry paths (approval and gate).
- [ ] Contributor unit tests: native blocker / ignore label / cross-repo blocker / no hold / blocker closed as not planned.

## Decisions

- D-23 (decided): design B; the reopen comes from existing vscodeclaude eligibility.
- D-09 is settled in S1; this issue reads the label by its `internal_id`, not by name.
- D-13 decided: held = ignore label or open native blocker; reasons from data.

## Dependencies / references

- Read first: `docs/hub/requirements.md` (R-20..R-23, R-106), `docs/hub/architecture.md` (§3 core model: held, work groups; Extension points: row-assessment contributors), `docs/hub/open-decisions.md` (D-23), `docs/hub/mcp-workspace-improvements.md` (W-1).
- Code: `src/mcp_coder/workflow_utils/issue_helpers.py` (`ignore_reason`, `ignore_reasons`, `has_open_blocker`), `src/mcp_coder/workflows/vscodeclaude/assessment.py`, `issues.py`, `session_restart.py`, `src/mcp_coder/config/labels.json`.
- Epic {{EPIC}}; depends on {{F1}} (session launch), {{F4}} (dispatch gate), {{F5}} (blocking contributor, work groups), {{S1}} (label, approval).
