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

Today such an issue is approved to `status-02` like any other; the coordinator skips it while it is blocked and dispatches planning as soon as the blocker closes, on the stale analysis. After this issue approval parks an issue with an open native "blocked by" link at `status-01b:analysed-awaiting-blocker`: no bot and no session while blocked; when the last open blocker closes, a session opens with `/issue_analyse_supervisor`, which re-analyses against the merged code and approves to `status-02`. Ignore labels (`blocked`, `wait`, `Overview`, `Epic`) keep today's meaning: approval still sets 02, the coordinator skips the issue while the label is there, no re-analysis (D-23) — they say nothing about incoming code changes.

## Scope

**Label** (`src/mcp_coder/config/labels.json`, `workflow_labels`)
- `status-01b:analysed-awaiting-blocker` (D-23), an optional status between 01 and 02 (letter suffix as in `14i` / `03f`). Description ≤ 100 chars, e.g. "Analysed while blocked; re-analyse once the blocker has merged".
- `category: human_action`: the coordinator only dispatches `bot_pickup` labels (`_filter_eligible_issues()` / `get_eligible_issues()` in `cli/commands/coordinator/core.py`, moved to `workflows/coordinator/` by G1 in parallel — use whichever path is on `main`), so it never picks this up; `issue-stats` lists it under "Human Action Required"; Jenkins watch (`watch_labels.decide()`) answers your-turn. No new category needed.
- A `vscodeclaude` block with `commands: ["/issue_analyse_supervisor"]` (a block is required for `human_action` by `tests/workflows/vscodeclaude/test_types.py`, which also counts the `human_action` labels: 34 → 35). No `attention` field (F3, D-22): waiting is calm.
- `workflows/vscodeclaude/issues.py` `_get_status_priority()` matches `status-(\d+):`; `01b` gives priority 0 (sorted last), like every suffixed label today (`03f`, `14i`, …). Leave it unchanged: a new regex would reorder today's launches.
- **Shared file:** G4 edits `ignore_labels`, F3 adds `attention` to existing entries. S1 touches every promotable entry (`promotable` → `promotes_to`), so F3's `attention` lines may sit next to S1's; whoever merges second rebases.

**`/approve` targets in `labels.json` (D-09)**
- Two optional fields on `workflow_labels` entries, label names as values: `promotes_to` (target of `/approve`) and `promotes_to_when_blocked` (target instead when the issue has an open native blocked-by link). `status-01:created` and `status-01b`: `promotes_to: status-02:awaiting-planning`, `promotes_to_when_blocked: status-01b:analysed-awaiting-blocker`. `status-04` → `promotes_to: status-05:plan-ready`, `status-07` → `status-08:ready-pr` (today's next entries). List order no longer matters for `/approve`; 01b may sit right after 01.
- `promotes_to` replaces `promotable` (removed from `labels.json`, `tests/workflows/config/test_labels.json`, `labels_schema.md`).
- `build_promotions()` (`cli/commands/define_labels_actions.py`) returns `(current, target, target_when_blocked | None)` from the fields instead of pairing with the next entry.
- `validate_labels_config()` (`config/label_config.py`): the two promotable rules (has a next label; next not a failure) become: `promotes_to` / `promotes_to_when_blocked` name an existing workflow label; neither is a `failure` label; `promotes_to_when_blocked` requires `promotes_to`. "Exactly one default" and the 50-char rule stay.
- **`/approve` Action** (`generate_approve_command_yml`): for a status with `promotes_to_when_blocked`, `github-script` reads `GET /repos/{owner}/{repo}/issues/{n}/dependencies/blocked_by` (`github.request(...)`; no state filter on the endpoint, so filter `state === "open"` in the script; one extra request per approval) and sets `promotes_to_when_blocked` when a blocker is open, else `promotes_to`. Comments: "promoted to 02, the bot can pick it up" / "parked at 01b: blocked by #N, re-analysis once it is merged" / 01b still blocked: "still blocked by #N" (label stays). Blocker check fails (error, 404) → `promotes_to` (02); F4's gate parks it at the next coordinator cycle. The "Cannot promote" status list stays generated from the promotions.
- **Permissions:** the job keeps `permissions: issues: write` (workflow level `permissions: {}`). Enough: GitHub lists the `blocked_by` GET under the Issues repository permission, read; write includes read. Confirm in analysis what the endpoint returns for a blocker in a private repo `GITHUB_TOKEN` can't read (if omitted → 02, the gate parks).

**Parks** = an open native blocked-by link only (D-23; `workflow_utils.issue_helpers.has_open_blocker()`). Held (D-13) stays wider — any `ignore_labels` label or an open blocker — and still means no bot run and no session, but an ignore label alone never parks.

**Approval sets 01b when natively blocked** (`.claude/skills/issue_approve/SKILL.md`)
- Step 3's table (current → next) gains a column "next when blocked" and mirrors `promotes_to` / `promotes_to_when_blocked`; a test asserts the table equals the fields in `labels.json`, so the targets are defined once (D-09). (The skill keeps a table: it runs in repos without the bundled `labels.json`.) For a status with `promotes_to_when_blocked`: an open blocker on the `Blocked by:` line of `github_issue_view` → `github_issue_set_status(status=<promotes_to_when_blocked>, from_status=<current>)`, else `promotes_to`. Report names the blocker: `status-01:created → status-01b (blocked by #N)`. An ignore label → 02 as today.
- `status-01b` still blocked → `promotes_to_when_blocked` is its own status: not promoted, report "still blocked by …"; no open blocker left → 02.
- `.claude/agents/issue-approver.md` follows that file, so `/issue_analyse_supervisor` (`.claude/skills/issue_analyse_supervisor/SKILL.md`) parks natively blocked issues without a change of its own. Update its "After approval" note: 01b means the issue waits for its blocker and is re-analysed afterwards, not planned.
- The skill needs no ignore-label names: the rule reads only the `Blocked by:` line that `github_issue_view` already prints (open / closed per blocker), which works in every repo. Design B's remaining cost: the blocker check lives in skill prose, the Action's script and Python (F4's gate); the targets live once, in `labels.json`.
- No separate skill.

**Dispatch gate** (safety net for natively blocked `status-02` issues): F4, in the shared dispatch filter; it takes its targets from the same two fields (D-09).

**vscodeclaude** (`workflows/vscodeclaude/`)
- No session while the issue is held: `_is_issue_eligible()` (`issues.py`) already drops issues with an ignore label or open native blocker via `ignore_reason()`. Add tests for the new label: held → not eligible; last hold ended → eligible, session starts with `/issue_analyse_supervisor`.
- Existing session from the first analysis when the label changes 01 → 01b while blocked: today's rules apply (`assessment._issue_facts()`: a natively blocked session is kept, a label-blocked one cleaned up). Confirm in analysis and test.

**Docs**
- `src/mcp_coder/config/labels_schema.md`: rows for `promotes_to` and `promotes_to_when_blocked` replace the `promotable` row; the `failure` row's "Promotable labels cannot target failure labels" points at the new fields.
- `docs/getting-started/label-setup.md` and `docs/architecture/architecture.md` mention `promotable`: switch to `promotes_to`.
- `docs/processes-prompts/github_Issue_Workflow_Matrix.html`: a card for the label (`tests/docs/test_workflow_matrix.py` requires one per label, with its `commands`).
- `docs/processes-prompts/processes/01-issue-discussion.md`, `docs/processes-prompts/claude_cheat_sheet.md`: approval of an issue with an open native blocker parks it at 01b; ignore labels don't.
- After release: `gh-tool define-labels --generate-github-actions` per repo creates the label and regenerates `approve-command.yml` (the promotions change).

**Tests**
- `tests/config/test_label_config.py`: the promotable tests (`test_promotable_without_next_raises`, `test_promotable_targeting_failure_raises`, `test_valid_promotable_passes`; `test_pr_review_comments_label_definition` checks `promotes_to` instead) move to the new rules: unknown target, failure target, `promotes_to_when_blocked` without `promotes_to`, valid pair.
- `tests/cli/commands/test_define_labels_actions.py`: `build_promotions()` from the fields (order-independent, blocked target carried); generated YAML contains the `blocked_by` request, the three comments, the fallback to `promotes_to`, and `issues: write`.
- A test that `issue_approve/SKILL.md`'s step-3 table equals the fields in `labels.json`.

### Alternatives / ideas

B is chosen for now (D-23); a nicer design may replace it.

- **A — gate only:** approval always sets 02; only the dispatch gate (F4) parks natively blocked issues at 01b. One rule in one tested place, covers every path to 02. Cost: the label is right only at the next cycle, and nothing parks without a bot driver (hub Launch bot or `mcp-coder coordinator`) running.
- **C — transient `status-01a`:** approval sets 01a, a cycle resolves it to 01b or 02. Rejected for now: an extra transient label, and it misses issues blocked after approval.
- **B (chosen):** the skills set 01b at once; the gate is the safety net. Known cost: the blocker check lives in three places (skill prose, the Action's script, Python).

## Requirements covered

- **R-106** (part 1) the `status-01b` label; approval parks a natively blocked issue there (ignore labels don't park); bots and vscodeclaude leave it alone while blocked; a session re-analyses once the last open blocker closes.

## Out of scope

- Dispatch gate moving a natively blocked `status-02` issue to 01b: F4.
- Hub display ("waiting on #N") and the end-to-end test of the loop: F13.
- `/epic_run` setting the label after analysing ahead (its "analyse without the approval" step): follow-up if wanted.

## Acceptance criteria

- [ ] The label exists in `labels.json` with `category: human_action` and `commands: ["/issue_analyse_supervisor"]`; the bundled config validates.
- [ ] `promotes_to` / `promotes_to_when_blocked` replace `promotable` in `labels.json`, `build_promotions()`, `validate_labels_config()` and `labels_schema.md`; validation rejects an unknown or failure target and `promotes_to_when_blocked` without `promotes_to`.
- [ ] Generated `/approve` Action: 01 without an open blocker → 02 ("promoted to 02, the bot can pick it up"); 01 with one → 01b ("parked at 01b: blocked by #N, re-analysis once it is merged"); 01b still blocked → stays ("still blocked by #N"); 01b unblocked → 02; blocker check fails → 02; 04 → 05 and 07 → 08 unchanged; `permissions` stays `issues: write`.
- [ ] The coordinator never dispatches an issue with this label (test on `_filter_eligible_issues()`).
- [ ] vscodeclaude opens no session for it while it has an open native blocker or an ignore label, and opens one with `/issue_analyse_supervisor` once nothing holds it (tests on `_filter_eligible_vscodeclaude_issues()`).
- [ ] `/issue_approve`: 01 with an open native blocker → 01b; 01 without one → 02 (unchanged, also when it carries `blocked` / `wait`); 01b without an open blocker → 02; 01b still blocked → not promoted; `--repo` supported.
- [ ] `/issue_analyse_supervisor` (via the issue-approver agent) parks a natively blocked issue at 01b.
- [ ] Workflow matrix card and docs updated; `test_workflow_matrix.py`, `test_types.py` pass.
- [ ] pylint, mypy, pytest (fast set) pass.

## Decisions

- **D-23 (decided, B for now):** skills set 01b when the issue has an open native blocker, F4's gate is the safety net; ignore labels never park; alternatives above, revisit allowed.
- **D-09 (decided):** `promotes_to` / `promotes_to_when_blocked` on `labels.json` entries replace `promotable`; the `/approve` Action, the approve skills and F4's gate take their targets from them; list order no longer matters. Rejected: 01b elsewhere in the list without `/approve` support; Action always to 02 with only the gate parking.
- D-13 (decided): held = ignore label or open native "blocked by"; only the blocker parks.

## Dependencies / references

- Read first: docs/hub/requirements.md (R-106, R-20, R-21), docs/hub/open-decisions.md (D-09, D-13, D-23).
- Code: `.claude/skills/issue_approve/SKILL.md`, `.claude/agents/issue-approver.md`, `.claude/skills/issue_analyse_supervisor/SKILL.md`, `src/mcp_coder/workflow_utils/issue_helpers.py` (`has_open_blocker`, `ignore_reason`), `src/mcp_coder/workflows/vscodeclaude/issues.py`, `src/mcp_coder/config/labels.json`, `src/mcp_coder/config/label_config.py` (`validate_labels_config`), `src/mcp_coder/cli/commands/define_labels_actions.py` (`build_promotions`, `generate_approve_command_yml`).
- Epic {{EPIC}}; depends on nothing; blocks {{F4}} (gate writes the label, reads `promotes_to_when_blocked`), {{F13}}.
- Shares `src/mcp_coder/config/labels.json` with {{G4}} and {{F3}}; `label_config.py` and `labels_schema.md` with {{G4}} and {{F3}}.
