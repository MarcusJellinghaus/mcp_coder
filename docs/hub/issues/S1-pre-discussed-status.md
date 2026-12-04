<!--
title: Pre-discussed status (part 1): label, skill to set it, coordinator and vscodeclaude treat it as waiting
repo: MarcusJellinghaus/mcp_coder
labels: [github label, enhancement, vscodeclaude]
step: S1
depends_on: []
blocks: [F13]
-->

**Blocked by** nothing. Part of epic {{EPIC}} (step S1).

## Purpose

In an epic, the next sub-issue is often discussed while its predecessor is still in work. Today it either stays at `status-01:created` (vscodeclaude keeps reopening it, nobody can see the discussion is done as far as it can go) or is approved to `status-02` too early. After this issue a sub-issue can be parked as "pre-discussed": the discussion is done up to what the blocker decides, nobody picks it up while it is blocked, and it returns to a human once the blocker is gone.

## Scope

**Label** (`src/mcp_coder/config/labels.json`, `workflow_labels`)
- New label, name and number per D-09. Proposal: `status-01b:pre-discussed`. Alternatives: `status-01p:pre-discussed`; `status-01w:waiting-on-blocker` (letter suffixes follow `14i` / `03f`).
- `category: human_action`: the coordinator only dispatches `bot_pickup` labels (`_filter_eligible_issues()` / `get_eligible_issues()` in `cli/commands/coordinator/core.py`), so it never picks this up; `issue-stats` lists it under "Human Action Required"; Jenkins watch (`watch_labels.decide()`) answers your-turn. No new category needed.
- A `vscodeclaude` block (required for `human_action` by `tests/workflows/vscodeclaude/test_types.py`, which also counts the `human_action` labels: 34 → 35). With `commands` (e.g. `["/issue_analyse", "/discuss"]`), vscodeclaude opens a session to finish the discussion once nothing holds the issue; without `commands` it is display-only and only F13 reopens it. Settle in analysis.
- **Position in the list matters.** `promotable` targets the next entry (`build_promotions()` in `cli/commands/define_labels_actions.py`, checked by `validate_labels_config()`). Placed right after `status-01`, `/approve` would promote 01 → pre-discussed. Keep 01 → 02 by placing the label elsewhere (not directly after a promotable label), non-promotable; or add an explicit target field (`promotes_to`) to the schema. Settle in analysis.
- `workflows/vscodeclaude/issues.py` `_get_status_priority()` matches `status-(\d+):`; a suffixed number like `01b` gives priority 0 (sorted last). Acceptable or adjust the regex.
- **Shared file:** G4 also edits `labels.json` (`ignore_labels`). Different sections; whoever merges second rebases.

**Skill** (new `.claude/skills/issue_pre_discussed/SKILL.md`, name to settle; sibling of `.claude/skills/issue_approve/SKILL.md`)
- Same frontmatter pattern: `disable-model-invocation: true`, `allowed-tools` limited to `github_issue_view`, `git`, `github_issue_set_status`, `get_reference_projects`, `read_file`.
- Same issue resolution and "Cross-Repo Issues" handling (point to `issue_approve`'s section rather than copying it).
- Sets the label with `github_issue_set_status(status=<pre-discussed>, from_status="status-01:created")`; same result handling table as `issue_approve` step 4.
- Precondition: the issue is held (an open "Blocked by" in `github_issue_view`, or an ignore label). Not held → stop: "nothing blocks it, use /issue_approve".
- `/issue_approve` gains the row pre-discussed → `status-02:awaiting-planning`, so finishing the discussion uses the usual approval.
- `tests/icoder/test_repo_skills.py`: add the skill to `STATUS_SKILLS`.

**vscodeclaude** (`workflows/vscodeclaude/`)
- No session while the issue is held: `_is_issue_eligible()` (`issues.py`) already drops issues with an ignore label or open native blocker via `workflow_utils.issue_helpers.ignore_reason()`. Add tests for the new label: held → not eligible; blocker closed → eligible (if it has `commands`).
- Existing session when the label changes 01 → pre-discussed while blocked: today's rules apply (`assessment._issue_facts()`: a natively blocked session is kept, a label-blocked one cleaned up). Confirm in analysis and test.

**Docs**
- `src/mcp_coder/config/labels_schema.md` only if the schema changes (`promotes_to`).
- `docs/processes-prompts/github_Issue_Workflow_Matrix.html`: a card for the label (`tests/docs/test_workflow_matrix.py` requires one per label, with its `commands`).
- `docs/processes-prompts/processes/01-issue-discussion.md`, `docs/processes-prompts/claude_cheat_sheet.md`, `docs/repository-setup/claude-code.md` (skill list).
- After release: `gh-tool define-labels` per repo creates the label; `--generate-github-actions` only if the promotions change.

## Requirements covered

- **R-106** (part 1) pre-discussed status between 01 and 02: the label and a sibling of `/issue_approve` that sets it; bots and vscodeclaude leave it alone while blocked.

## Out of scope

- Hub handling: shown as waiting while blocked, session reopened when the blocker merges: F13.
- `/epic_run` setting the label after analysing ahead (its "analyse without the approval" step): follow-up if wanted.

## Acceptance criteria

- [ ] The label exists in `labels.json` with `category: human_action` and a `vscodeclaude` block; the bundled config validates; `/approve` still promotes 01 → 02.
- [ ] The coordinator never dispatches an issue with this label (test on `_filter_eligible_issues()`).
- [ ] vscodeclaude opens no session for it while it has an open native blocker or an ignore label (tests on `_filter_eligible_vscodeclaude_issues()`).
- [ ] The new skill sets the label from `status-01:created` only, refuses an issue that nothing holds, and supports `--repo`.
- [ ] `/issue_approve` promotes pre-discussed → `status-02:awaiting-planning`.
- [ ] Workflow matrix card, `STATUS_SKILLS` and docs updated; `test_workflow_matrix.py`, `test_repo_skills.py`, `test_types.py` pass.
- [ ] pylint, mypy, pytest (fast set) pass.

## Decisions

- **D-09 (open, settle here):** name, number, and how `/approve` avoids promoting 01 to it (non-promotable placement elsewhere in the list, or a `promotes_to` field). Proposal `status-01b:pre-discussed`; alternatives above.
- To settle in analysis: `commands` or display-only; list position vs. `promotes_to`; skill name; whether an ignore label (not only a native blocker) counts as held.
- D-13 (decided): held = ignore label or open native "blocked by".

## Dependencies / references

- Read first: docs/hub/requirements.md (R-106, R-20, R-21), docs/hub/open-decisions.md (D-09, D-13).
- Epic {{EPIC}}; depends on nothing; blocks {{F13}}.
- Shares `src/mcp_coder/config/labels.json` with {{G4}}.
