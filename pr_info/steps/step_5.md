# Step 5 — process docs, `epic_run` skill, D-09 comment text

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_5.md` exactly. This step only changes prose. Run format, pylint, mypy and the fast pytest set (the doc tests must still pass). Make one commit.

## Goal

Every description of approval says: an issue with an open native "blocked by" link is parked at `status-01b:analysed-awaiting-blocker`, and is re-analysed once the blocker has merged; ignore labels don't park.

## WHERE / WHAT

- `docs/processes-prompts/processes/01-issue-discussion.md`
  - Status table (near line 10): add the row `` `status-01b:analysed-awaiting-blocker` | human_action ``.
  - Transition line (line ~12): `` `status-01:created` → `status-02:awaiting-planning` (or → `status-01b:analysed-awaiting-blocker` with an open native blocker; 01b → 02 after re-analysis) ``.
  - Line ~21 (supervisor) and the command table rows for `/issue_approve` / `/issue_analyse_supervisor` (lines ~32–33): target "`status-02:awaiting-planning`, or `status-01b` with an open native blocker".
  - Add a short note: ignore labels (`blocked`, `wait`, …) don't park.
  - Add a note: restarting an existing 01b session only fetches (no pull). If the issue was re-blocked after the session launched, a later re-analysis may run on a checkout without the merged blocker — rare and accepted.
- `docs/processes-prompts/claude_cheat_sheet.md`
  - line ~15: "approves it when no questions remain (→ 02, or → 01b with an open native blocker)"
  - line ~19: "Approve issue to start planning (parks at 01b while natively blocked)"
- `docs/processes-prompts/development-process.md` line ~88: "approves (→ 02)" → "approves (→ 02; → 01b while the issue has an open native blocker, re-analysed after it merges)".
- `.claude/skills/epic_run/SKILL.md`
  - line ~39 (Analysis): "It ends with the 01→02 approval" → "It ends with the 01→02 approval (01→01b while a native blocker is open; 01b→02 after the re-analysis)".
  - line ~45 (Approvals): "only 01→02" → "only 01→02 or 01→01b, and 01b→02".
  - line ~59 (Resume): "an open `status-01` sub-issue …" → "an open `status-01` or `status-01b` sub-issue …".
  - line ~71 (Writes outside the flow): "beyond analysis and 01→02" → "beyond analysis and 01→02 / 01→01b / 01b→02".
  - line ~110 (workflow status changes): "the 01→02 approval" → "the 01→02 or 01→01b approval and 01b→02".
- `docs/hub/open-decisions.md` D-09 row (line ~23): replace the comment list
  "promoted to 02, the bot can pick it up" / "parked at 01b: …" / "still blocked by #N"
  with: generic "promoted to `<target>`" (also 04 → 05, 07 → 08) / "parked at 01b: blocked by #N, re-analysis once it is merged" (another repo: `owner/repo#N`) / 01b still blocked: "still blocked by #N" (label stays) / open count > 0 with no readable open blocker: "blocked by N issue(s) the token cannot read".

  Also: the open count comes from `issue_dependencies_summary`, and the `blocked_by` list (`per_page: 100`) only names readable blockers. Keep the rest of the row.

## Tests

No new tests. `tests/docs/test_workflow_matrix.py` and the full fast set must still pass.
