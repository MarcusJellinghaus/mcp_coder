<!--
title: Hub: pre-discussed status — wait while blocked, reopen the session when the blocker is done
repo: MarcusJellinghaus/mcp_coder
labels: [enhancement, vscodeclaude]
step: F13
depends_on: [F5, S1]
blocks: []
-->

**Blocked by** {{F5}}, {{S1}}. Part of epic {{EPIC}} (step F13).

## Purpose

An issue can be discussed early but only finished after another issue lands (S1 adds the pre-discussed status for that). After this issue the hub shows such an issue as calmly waiting while its blocker is open, and when the blocker is done the issue turns into "needs me" and a session opens to finish the discussion — no one has to remember it.

## Scope

- **Assessment contributor** `hub/core/assess/pre_discussed.py`, registered in `assess_row()` after F5's blocking contributor:
  - Pre-discussed label (S1, D-09) **and** an open native blocker → held, attention none, Next Action "waiting for #N (repo)", why-line "pre-discussed; resumes when #N closes". Not counted as "waiting on me" in the priority sort (R-23).
  - Pre-discussed and no open blocker → human row "finish discussion", priority "waiting on me"; F1's Launch interactive opens the session with the commands S1 put on the label's `vscodeclaude` entry in `labels.json`.
- **Blocker state** from MW1's `blocked_by` refs (with state) via F5's work groups, including cross-repo blockers. "Blocker merges" = blocker issue closed (its PR merged with `Closes #N`); a blocker closed as not planned counts too (settle in analysis).
- **Session reopen**: no new launch path. Today `ignore_reasons(labels, has_open_blocker, ignore_labels)` (`workflow_utils/issue_helpers.py`) keeps the issue out of vscodeclaude while blocked; once MW1 / the incremental refresh reports the blocker closed, the next Launch interactive cycle picks it up. If a session folder from the first discussion still exists, `session_restart` reuses it. This issue verifies that path end to end and closes gaps found.
- **Freshness**: link changes don't move `updated_at`; the cache re-reads issues with open blockers on each incremental refresh (mcp-workspace `cache_dependencies.py`). F7's quick refresh of the blocker or the blocked row speeds it up.
- One log line when a pre-discussed issue becomes unblocked.

## Requirements covered

- R-106 (part b) Hub handling of the pre-discussed status: waiting while blocked; a session reopens to finish the discussion once the blocker merges.

## Out of scope

- The label, its name / number (D-09), the `/issue_approve` sibling, coordinator and vscodeclaude treating it as human: S1.
- Hold reasons, blocked-by tooltip and work-group tree: F5.
- Notifications on the transition: F11 covers red rows only; a "needs me" notification for this case is not planned.

## Acceptance criteria

- [ ] A pre-discussed issue with an open blocker shows held, no attention colour, Next Action "waiting for #N", and gets no session.
- [ ] Closing the blocker (same repo or another configured repo) turns the row into "finish discussion" within one incremental refresh, or at once after a quick refresh.
- [ ] With Launch interactive on, a session opens with the label's configured commands; an existing session folder is reused.
- [ ] Pre-discussed without any blocker behaves as a normal human row.
- [ ] Contributor unit tests: blocked / unblocked / cross-repo blocker / no blocker / blocker closed as not planned.

## Decisions

- D-09 (label name and number) is settled in S1; this issue reads the label by its `internal_id`, not by name.
- D-13 decided: held = ignore label or open native blocker; reasons from data.

## Dependencies / references

- Read first: `docs/hub/requirements.md` (R-20..R-23, R-106), `docs/hub/architecture.md` (§3 core model: held, work groups; Extension points: row-assessment contributors), `docs/hub/mcp-workspace-improvements.md` (W-1).
- Code: `src/mcp_coder/workflow_utils/issue_helpers.py` (`ignore_reasons`, `has_open_blocker`), `src/mcp_coder/workflows/vscodeclaude/assessment.py`, `issues.py`, `session_restart.py`, `src/mcp_coder/config/labels.json`.
- Epic {{EPIC}}; depends on {{F5}} (blocking contributor, work groups), {{S1}} (label and its human handling).
