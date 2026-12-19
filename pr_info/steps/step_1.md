# Step 1 — The six `status-11*` labels and every file that mirrors `labels.json`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md`.
> Add the six `status-11*` labels to `labels.json`, update the tests that pin the
> label set first, then every mirrored file listed below. One commit; all checks
> pass. Do not touch hub logic (step 2) or `vscodeclaude/status.py` (step 3).

## WHERE

- `src/mcp_coder/config/labels.json`
- `.github/workflows/approve-command.yml`
- `docs/repository-setup/github.md`, `docs/getting-started/label-setup.md`
- `.claude/skills/issue_approve/SKILL.md`
- `docs/processes-prompts/github_Issue_Workflow_Matrix.html`
- `src/mcp_coder/hub/ui/legend.py`
- `tools/jenkins_status_check.md`
- Tests: `tests/config/test_label_config_bundled.py`,
  `tests/config/test_label_config_promotions.py`,
  `tests/cli/commands/test_define_labels.py`,
  `tests/cli/commands/test_define_labels_sync.py`,
  `tests/hub/core/columns/test_basic.py`,
  `tests/workflows/vscodeclaude/test_types.py`

## Tests first

1. `test_define_labels.py`: label count 49 → 55; add the six names to the
   ordered name list after `status-17f-ci-unknown:code-review-ci-unknown`,
   before `status-99:merged`, in this order: `11`, `11i`, `11q`, `11f`,
   `11f-timeout`, `11f-mcp`.
2. `test_define_labels_sync.py`: 48 → 54 (all three places).
3. `test_types.py`: `human_action` count 35 → 39.
4. `test_basic.py::test_status_sort_follows_the_workflow_descending`: insert
   `"11f-timeout", "11f-mcp", "11f", "11q", "11i", "11",` between `"02"` and
   `"01b"`.
5. `test_label_config_promotions.py::test_bundled_config`: append
   `("status-11q:issue-your-turn", "status-02:awaiting-planning", "status-01b:analysed-awaiting-blocker")`;
   update the docstring ("promotes 01, 01b, 04, 07 and 11q").
6. `test_label_config_bundled.py`, new cases (follow the `REVIEW_LABELS` style):
   - `ISSUE_ANALYSIS_LABELS`: the six `(internal_id, name, category)` tuples,
     parametrised presence test plus a `build_label_lookups` mapping test.
   - `issue_analysing` has `stale_timeout_minutes == 30`.
   - The three `11f*` ids: `failure is True`, `attention == "red"`,
     `commands == ["/check_branch_status"]`, no `requires_branch`.
   - `issue_your_turn`: has a `vscodeclaude` block without `commands`;
     `promotes_to == "status-02:awaiting-planning"`,
     `promotes_to_when_blocked == "status-01b:analysed-awaiting-blocker"`.

## WHAT — `labels.json` entries (insert after `code_review_ci_unknown`)

```json
{
  "internal_id": "issue_analysis_bot",
  "name": "status-11:issue-analysis-bot",
  "color": "6ee7b7",
  "description": "Issue queued for automated issue analysis",
  "category": "bot_pickup",
  "flow": 21
},
{
  "internal_id": "issue_analysing",
  "name": "status-11i:issue-analysing",
  "color": "a7f3d0",
  "description": "Issue being analysed (auto/in-progress)",
  "category": "bot_busy",
  "flow": 23,
  "stale_timeout_minutes": 30
},
{
  "internal_id": "issue_your_turn",
  "name": "status-11q:issue-your-turn",
  "color": "34d399",
  "description": "Issue analysed: open questions or a draft await the author",
  "category": "human_action",
  "flow": 25,
  "promotes_to": "status-02:awaiting-planning",
  "promotes_to_when_blocked": "status-01b:analysed-awaiting-blocker",
  "vscodeclaude": {
    "emoji": "🙋",
    "display_name": "ISSUE YOUR TURN",
    "stage_short": "issue-your-turn",
    "color": "green"
  }
},
{
  "internal_id": "issue_analysis_failed",
  "name": "status-11f:issue-analysis-failed",
  "color": "b60205",
  "description": "Automated issue analysis failed",
  "category": "human_action",
  "flow": 27,
  "failure": true,
  "attention": "red",
  "vscodeclaude": {
    "emoji": "❌",
    "display_name": "ISSUE ANALYSIS FAILED",
    "stage_short": "issue-analysis-fail",
    "commands": ["/check_branch_status"],
    "color": "red"
  }
},
{
  "internal_id": "issue_analysis_timeout",
  "name": "status-11f-timeout:issue-analysis-llm-timeout",
  "color": "e99695",
  "description": "LLM timed out during automated issue analysis",
  "category": "human_action",
  "flow": 27,
  "failure": true,
  "attention": "red",
  "vscodeclaude": {
    "emoji": "⏱️",
    "display_name": "ISSUE ANALYSIS LLM TIMEOUT",
    "stage_short": "issue-analysis-timeout",
    "commands": ["/check_branch_status"],
    "color": "red"
  }
},
{
  "internal_id": "issue_analysis_mcp",
  "name": "status-11f-mcp:issue-analysis-mcp-unavailable",
  "color": "e99695",
  "description": "MCP server(s) failed to connect during automated issue analysis",
  "category": "human_action",
  "flow": 27,
  "failure": true,
  "attention": "red",
  "vscodeclaude": {
    "emoji": "🔌",
    "display_name": "ISSUE ANALYSIS MCP UNAVAILABLE",
    "stage_short": "issue-analysis-mcp-fail",
    "commands": ["/check_branch_status"],
    "color": "red"
  }
}
```

Descriptions must not invite anyone to set the labels (they show in GitHub,
`set-status --help` and the hub legend before anything picks up `status-11`).

## HOW — mirrored files

- **Approve workflow** (`.github/workflows/approve-command.yml`, and the printed
  copies in `docs/repository-setup/github.md` and
  `docs/getting-started/label-setup.md`): only the `const promotions = {...};`
  line changes. Append, before the closing `}`:
  `, "status-11q:issue-your-turn": {"to": "status-02:awaiting-planning", "whenBlocked": "status-01b:analysed-awaiting-blocker"}`.
  The tests in `tests/cli/commands/test_define_labels_actions.py` compare the
  committed file and both docs with `generate_approve_command_yml` output for
  the bundled config, character for character — use them to confirm.
- **`.claude/skills/issue_approve/SKILL.md`**: add row
  `| \`status-11q:issue-your-turn\` | \`status-02:awaiting-planning\` | \`status-01b:analysed-awaiting-blocker\` |`
  as the last row of the promotion table (`tests/config/test_issue_approve_skill_table.py`).
- **Workflow matrix HTML**: add an optional row after "Row 8: Automated plan
  review", modelled on it: label "Automated issue analysis — analyse-issue
  (optional, not active yet)", a short note line (11i → 11q; error → 11f*; no
  `set-status status-11` command), and a card for each of the six labels
  (`label-name` = full label name, `label-description` = the JSON description).
  `11q` sits in the Human Action cell without an auto-command; the three `11f*`
  cards carry `<div class="auto-command">&#x25b6; Auto: <code>/check_branch_status</code></div>`.
  Add one CSS colour class per label (e.g. `.status-issue-analysis-bot`) using
  its JSON colour, and add the new labels to the matching swatches of the
  "Color Reference" section (all colours are reused, no new swatch).
- **`hub/ui/legend.py`** `LEVEL_EXAMPLES[Attention.RED]`:
  `03f/06f/09f/14f/17f` → `03f/06f/09f/11f/14f/17f`.
- **`docs/repository-setup/github.md`** "Default timeouts": add
  `| status-11i:issue-analysing | 30 minutes |` after the `09` row.
- **`tools/jenkins_status_check.md`** step 3: add `11i` to the `bot_busy` list.
  Do not add `11` to the pickup list (#1934).

## ALGORITHM

None — data and documentation only.

## DATA

`get_promotions(bundled)` now returns five tuples, `11q` last.
`load_label_catalogue()` gains six `StatusInfo` entries; `11q` has
`session_eligible=False`, `step=None`.
