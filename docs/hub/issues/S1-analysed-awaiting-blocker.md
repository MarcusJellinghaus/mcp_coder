<!--
title: Analysed, awaiting blocker: status-01b, set by approval when the issue is held
repo: MarcusJellinghaus/mcp_coder
labels: [github label, enhancement, vscodeclaude]
step: S1
depends_on: []
blocks: [F4, F13]
-->

**Blocked by** nothing. Part of epic {{EPIC}} (step S1).

## Purpose

`/issue_analyse_supervisor` analyses an issue over several rounds. If the issue is blocked, that analysis ran against a codebase that will change when the blocker is merged. Once the blocker has merged, the analysis must run again against the new code before the issue goes to planning.

Today such an issue is approved to `status-02` like any other; the coordinator skips it while it is held and dispatches planning as soon as the hold ends, on the stale analysis. After this issue approval parks a held issue at `status-01b:analysed-awaiting-blocker`: no bot and no session while held; when the last hold ends, a session opens with `/issue_analyse_supervisor`, which re-analyses against the merged code and approves to `status-02`.

## Scope

**Label** (`src/mcp_coder/config/labels.json`, `workflow_labels`)
- `status-01b:analysed-awaiting-blocker` (D-23), an optional status between 01 and 02 (letter suffix as in `14i` / `03f`). Description ≤ 100 chars, e.g. "Analysed while blocked; re-analyse once the blocker has merged".
- `category: human_action`: the coordinator only dispatches `bot_pickup` labels (`_filter_eligible_issues()` / `get_eligible_issues()` in `cli/commands/coordinator/core.py`), so it never picks this up; `issue-stats` lists it under "Human Action Required"; Jenkins watch (`watch_labels.decide()`) answers your-turn. No new category needed.
- A `vscodeclaude` block with `commands: ["/issue_analyse_supervisor"]` (a block is required for `human_action` by `tests/workflows/vscodeclaude/test_types.py`, which also counts the `human_action` labels: 34 → 35). No `attention` field (F3, D-22): waiting is calm.
- **Placement (D-09, open).** `promotable` targets the next entry (`build_promotions()` in `cli/commands/define_labels_actions.py`, checked by `validate_labels_config()`). Placed right after `status-01`, `/approve` would promote 01 → 01b. Keep 01 → 02 by placing the label elsewhere (not directly after a promotable label), non-promotable; or add an explicit target field (`promotes_to`) to the schema. Settle in analysis.
- `workflows/vscodeclaude/issues.py` `_get_status_priority()` matches `status-(\d+):`; `01b` gives priority 0 (sorted last). Acceptable or adjust the regex.
- **Shared file:** G4 edits `ignore_labels`, F3 adds `attention` to existing entries. Different entries; whoever merges second rebases.

**Held** = any `ignore_labels` label or an open native blocked-by link (D-13, `workflow_utils.issue_helpers.ignore_reason()`); any hold counts.

**Approval sets 01b when held** (`.claude/skills/issue_approve/SKILL.md`)
- Step 3 gains a hold check before promoting `status-01:created`: an open blocker on the `Blocked by:` line of `github_issue_view`, or an ignore label on the issue → `github_issue_set_status(status="status-01b:analysed-awaiting-blocker", from_status="status-01:created")` instead of 02. Report names the hold: `status-01:created → status-01b (held by #N / <label>)`.
- New row `status-01b` → `status-02:awaiting-planning` when nothing holds the issue any more; still held → not promoted, report "still held by …".
- `.claude/agents/issue-approver.md` follows that file, so `/issue_analyse_supervisor` (`.claude/skills/issue_analyse_supervisor/SKILL.md`) parks held issues without a change of its own. Update its "After approval" note: 01b means the issue waits for its blocker and is re-analysed afterwards, not planned.
- How the skill knows the ignore-label names (a list in its prose, or reading `labels.json`, which other repos don't have): settle in analysis. This is design B's known cost: the hold rule lives in skill prose and in Python.
- No separate skill.

**Dispatch gate** (safety net for held `status-02` issues): F4, in the shared dispatch filter.

**vscodeclaude** (`workflows/vscodeclaude/`)
- No session while the issue is held: `_is_issue_eligible()` (`issues.py`) already drops issues with an ignore label or open native blocker via `ignore_reason()`. Add tests for the new label: held → not eligible; last hold ended → eligible, session starts with `/issue_analyse_supervisor`.
- Existing session from the first analysis when the label changes 01 → 01b while blocked: today's rules apply (`assessment._issue_facts()`: a natively blocked session is kept, a label-blocked one cleaned up). Confirm in analysis and test.

**Docs**
- `src/mcp_coder/config/labels_schema.md` only if the schema changes (`promotes_to`).
- `docs/processes-prompts/github_Issue_Workflow_Matrix.html`: a card for the label (`tests/docs/test_workflow_matrix.py` requires one per label, with its `commands`).
- `docs/processes-prompts/processes/01-issue-discussion.md`, `docs/processes-prompts/claude_cheat_sheet.md`: approval of a held issue parks it at 01b.
- After release: `gh-tool define-labels` per repo creates the label; `--generate-github-actions` only if the promotions change.

### Alternatives / ideas

B is chosen for now (D-23); a nicer design may replace it.

- **A — gate only:** approval always sets 02; only the dispatch gate (F4) parks held issues at 01b. One rule in one tested place, covers every path to 02. Cost: the label is right only at the next cycle, and nothing parks without a bot driver (hub Launch bot or `mcp-coder coordinator`) running.
- **C — transient `status-01a`:** approval sets 01a, a cycle resolves it to 01b or 02. Rejected for now: an extra transient label, and it misses issues blocked after approval.
- **B (chosen):** the skills set 01b at once; the gate is the safety net. Known cost: the hold rule lives in two places (skill prose and Python).

## Requirements covered

- **R-106** (part 1) the `status-01b` label; approval parks a held issue there; bots and vscodeclaude leave it alone while held; a session re-analyses once the last hold ends.

## Out of scope

- Dispatch gate moving a held `status-02` issue to 01b: F4.
- Hub display ("waiting on #N" with the hold reason) and the end-to-end test of the loop: F13.
- `/epic_run` setting the label after analysing ahead (its "analyse without the approval" step): follow-up if wanted.

## Acceptance criteria

- [ ] The label exists in `labels.json` with `category: human_action` and `commands: ["/issue_analyse_supervisor"]`; the bundled config validates; `/approve` still promotes 01 → 02.
- [ ] The coordinator never dispatches an issue with this label (test on `_filter_eligible_issues()`).
- [ ] vscodeclaude opens no session for it while it has an open native blocker or an ignore label, and opens one with `/issue_analyse_supervisor` once nothing holds it (tests on `_filter_eligible_vscodeclaude_issues()`).
- [ ] `/issue_approve`: held 01 → 01b; unheld 01 → 02 (unchanged); unheld 01b → 02; held 01b → not promoted; `--repo` supported.
- [ ] `/issue_analyse_supervisor` (via the issue-approver agent) parks a held issue at 01b.
- [ ] Workflow matrix card and docs updated; `test_workflow_matrix.py`, `test_types.py` pass.
- [ ] pylint, mypy, pytest (fast set) pass.

## Decisions

- **D-23 (decided, B for now):** skills set 01b when held, F4's gate is the safety net; alternatives above, revisit allowed.
- **D-09 (open, settle here):** placement in `labels.json` so `/approve` never promotes 01 to 01b (non-promotable placement elsewhere in the list, or `promotes_to` / a `promotable` rule).
- To settle in analysis: how the skill learns the ignore-label names; `_get_status_priority()` regex.
- D-13 (decided): held = ignore label or open native "blocked by"; any hold counts.

## Dependencies / references

- Read first: docs/hub/requirements.md (R-106, R-20, R-21), docs/hub/open-decisions.md (D-09, D-13, D-23).
- Code: `.claude/skills/issue_approve/SKILL.md`, `.claude/agents/issue-approver.md`, `.claude/skills/issue_analyse_supervisor/SKILL.md`, `src/mcp_coder/workflow_utils/issue_helpers.py` (`ignore_reason`), `src/mcp_coder/workflows/vscodeclaude/issues.py`, `src/mcp_coder/config/labels.json`.
- Epic {{EPIC}}; depends on nothing; blocks {{F4}} (gate writes the label), {{F13}}.
- Shares `src/mcp_coder/config/labels.json` with {{G4}} and {{F3}}.
