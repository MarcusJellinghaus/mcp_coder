# Summary — Issue #1936: issue-analysis statuses (`status-11*`) and their display in the hub

First step of epic #1912 (issue-based conversation). Adds the six `status-11*`
workflow labels and makes the hub show `status-11q:issue-your-turn` correctly.
Nothing sets these labels yet; the analysis workflow comes in #1933, coordinator
pickup and `/analyse` in #1934.

## Labels added to `src/mcp_coder/config/labels.json`

Inserted after `code_review_ci_unknown`, before `merged`.

| Label | `internal_id` | Category | Flow | Notes |
|---|---|---|---|---|
| `status-11:issue-analysis-bot` | `issue_analysis_bot` | bot_pickup | 21 | colour `6ee7b7` |
| `status-11i:issue-analysing` | `issue_analysing` | bot_busy | 23 | `stale_timeout_minutes` 30, colour `a7f3d0` |
| `status-11q:issue-your-turn` | `issue_your_turn` | human_action | 25 | colour `34d399`; `promotes_to` 02, `promotes_to_when_blocked` 01b; `vscodeclaude` block **without commands** |
| `status-11f:issue-analysis-failed` | `issue_analysis_failed` | human_action | 27 | failure, attention red, colour `b60205`, `/check_branch_status` |
| `status-11f-timeout:issue-analysis-llm-timeout` | `issue_analysis_timeout` | human_action | 27 | failure, attention red, colour `e99695`, `/check_branch_status` |
| `status-11f-mcp:issue-analysis-mcp-unavailable` | `issue_analysis_mcp` | human_action | 27 | failure, attention red, colour `e99695`, `/check_branch_status` |

Flows 22 and 24 stay free for #1935.

## Architectural / design changes

- **No new `labels.json` field, no new module.** `11q` is recognised by its
  `internal_id` through one constant, `ISSUE_YOUR_TURN_ID = "issue_your_turn"`,
  defined in `workflows/vscodeclaude/types.py`. The issue asked for "one constant
  in one hub module" (precedent `AWAITING_BLOCKER_ID`), but `workflows` sits
  below `hub` in the import-linter layers, so `vscodeclaude/status.py` cannot
  import from the hub. `types.py` is the lowest module that every user
  (hub contributors and `vscodeclaude/status.py`) already imports, so one
  definition serves all of them.
- **Why `11q` has no vscodeclaude commands:** a status with commands is
  "session eligible" and opens a VS Code session for an assigned issue. `11q`
  must not. So the hub rules that normally depend on `session_eligible` get an
  explicit `11q` case instead:
  - `next_action._action`, via a new helper `_issue_your_turn_action`
    (returns `Next | None`, like `_merge_failed_action`): `11q` → `your turn: answer or approve` (👤) when
    assigned to me or nobody, `waiting for @x` (👥) when assigned only to
    others. Placed after the label-problem check and before the hold check;
    applies when the row is not held or held only by blockers. Sessions and
    `blocked` / `wait` labels still win.
  - `priority.rank_of`: `11q` assigned to me ranks 1 ("waiting on me"), even
    when blockers hold it; the existing ignore-label check keeps `blocked` /
    `wait` out.
  - `unowned`: an unassigned `11q` gets a yellow warning with its own reason
    (`nobody assigned — answer or approve on GitHub`), also when blockers hold
    it.
  - `vscodeclaude/status.py`: the no-session row of `11q` keeps kind
    `awaiting_merge` but gets its own action text instead of
    `(awaiting merge)`.
- **One shared helper** `only_blocker_holds(reasons)` in
  `hub/core/assess/hold.py`: true when every hold reason is a `BlockerHold`
  (an empty list → true, i.e. "not held"). Used by `next_action` and
  `unowned`.
- **New lookup** `get_status_internal_id(status)` in
  `workflows/vscodeclaude/config.py`, next to `get_vscodeclaude_config`, so
  `status.py` can compare a label name with `ISSUE_YOUR_TURN_ID`.
- **Mirrors of `labels.json`** are updated by hand (generated workflow, its two
  doc copies, the `/issue_approve` promotion table, the workflow matrix HTML,
  legend examples, timeouts table, Jenkins status check).

## Files created or modified

### Step 1 — labels and mirrors
- `src/mcp_coder/config/labels.json` (modified)
- `.github/workflows/approve-command.yml` (modified — needs the `workflow` token scope to push)
- `docs/repository-setup/github.md` (modified: workflow copy, "Default timeouts")
- `docs/getting-started/label-setup.md` (modified: workflow copy)
- `.claude/skills/issue_approve/SKILL.md` (modified: promotion table)
- `docs/processes-prompts/github_Issue_Workflow_Matrix.html` (modified)
- `src/mcp_coder/hub/ui/legend.py` (modified: `LEVEL_EXAMPLES`)
- `tools/jenkins_status_check.md` (modified: busy list)
- `tests/config/test_label_config_bundled.py` (modified: new cases)
- `tests/config/test_label_config_promotions.py` (modified)
- `tests/cli/commands/test_define_labels.py` (modified)
- `tests/cli/commands/test_define_labels_sync.py` (modified)
- `tests/hub/core/columns/test_basic.py` (modified)
- `tests/workflows/vscodeclaude/test_types.py` (modified)

### Step 2 — hub rules for `11q`
- `src/mcp_coder/workflows/vscodeclaude/types.py` (modified: `ISSUE_YOUR_TURN_ID`)
- `src/mcp_coder/hub/core/assess/hold.py` (modified: `only_blocker_holds`)
- `src/mcp_coder/hub/core/assess/next_action.py` (modified)
- `src/mcp_coder/hub/core/assess/priority.py` (modified)
- `src/mcp_coder/hub/core/assess/unowned.py` (modified)
- `tests/hub/core/assess/next_action_rows.py` (modified: `S11Q` + catalogue entry)
- `tests/hub/core/assess/test_next_action_status.py` (modified)
- `tests/hub/core/assess/test_next_action_turn.py` (modified)
- `tests/hub/core/assess/test_priority.py` (modified)
- `tests/hub/core/assess/test_unowned.py` (modified)
- `tests/hub/core/assess/test_hold.py` (modified)
- `tests/hub/test_real_data_probe.py` (modified: allowed texts)
- `docs/hub/data-model.md`, `docs/hub/data-inventory/row-view.md`, `docs/hub/requirements.md` (modified)

### Step 3 — vscodeclaude status text
- `src/mcp_coder/workflows/vscodeclaude/config.py` (modified: `get_status_internal_id`)
- `src/mcp_coder/workflows/vscodeclaude/status.py` (modified)
- `tests/workflows/vscodeclaude/test_status_rows.py` (modified)
- `tests/workflows/vscodeclaude/test_config.py` (modified: `get_status_internal_id`)
- `tests/workflows/vscodeclaude/test_issues_eligibility.py` (modified)

## Out of scope
- The analysis command, its process page and `11f` recovery steps (#1933)
- Coordinator pickup, `/analyse`, label descriptions in `label-setup.md` (#1934)
- `status-11` in the pickup list of `tools/jenkins_status_check.md` (#1934)
- Dependency chart: an assigned `11q` shows "in progress" like other human statuses (unchanged)
