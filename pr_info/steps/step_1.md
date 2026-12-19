# Step 1 — The two auto-mode labels and their constants

## LLM prompt

Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md`. Write or update the tests first, then
make them pass. Change nothing outside this step. Finish with one commit.

## WHERE

- `src/mcp_coder/config/labels.json`
- `src/mcp_coder/workflows/analyse_issue/definition.py`
- `docs/processes-prompts/github_Issue_Workflow_Matrix.html`
- Tests: `tests/cli/commands/test_define_labels.py`, `tests/config/test_label_config_bundled.py`,
  `tests/workflows/analyse_issue/test_definition.py`

## WHAT

`labels.json`: insert after the `issue_analysis_bot` entry and after the `issue_analysing` entry respectively, so
the list order is 11, 11a, 11i, 11ai, 11q, matching the flow values:

```json
{
  "internal_id": "issue_analysis_auto_bot",
  "name": "status-11a:issue-analysis-auto-bot",
  "color": "6ee7b7",
  "description": "Issue queued for automated issue analysis with auto-approval",
  "category": "bot_pickup",
  "flow": 22
},
{
  "internal_id": "issue_analysing_auto",
  "name": "status-11ai:issue-analysing-auto",
  "color": "a7f3d0",
  "description": "Issue being analysed, approved if no questions remain (auto/in-progress)",
  "category": "bot_busy",
  "flow": 24,
  "stale_timeout_minutes": 30
}
```

`definition.py`:

```python
QUEUED_AUTO_LABEL_ID = "issue_analysis_auto_bot"
BUSY_AUTO_LABEL_ID = "issue_analysing_auto"

ACCEPTED_LABEL_IDS  # add QUEUED_AUTO_LABEL_ID and BUSY_AUTO_LABEL_ID (after BUSY_LABEL_ID)

_BOT_LABEL_IDS = (QUEUED_LABEL_ID, BUSY_LABEL_ID, QUEUED_AUTO_LABEL_ID, BUSY_AUTO_LABEL_ID)
COMMAND_SOURCE_LABEL_IDS = tuple(i for i in ACCEPTED_LABEL_IDS if i not in _BOT_LABEL_IDS)
```

The `COMMAND_SOURCE_LABEL_IDS` value stays the same (01, 01b, 11q, 11f*). Update its docstring to say "both
commands accept".

Matrix HTML: in the "Automated issue analysis" row, add two cards after the `11i` card, reusing the CSS classes of
the 11 / 11i cards (no new CSS):

- `step-number` `11a`, `label-name` `status-11a:issue-analysis-auto-bot`, the description from labels.json, `badge-pickup` "Waiting"
- `step-number` `11ai`, `label-name` `status-11ai:issue-analysing-auto`, the description, `badge-busy` "Working"

Extend the row's intro sentence with "`/analyse_auto` → 11a → 11ai → 02 / 01b when no questions remain, else 11q".

## Tests first

- `test_define_labels.py`: insert the two names into the expected sequence (after `status-11:…` and after `status-11i:…`).
- `test_label_config_bundled.py`: add both to `ISSUE_ANALYSIS_LABELS`; add a test that
  `issue_analysing_auto` has `stale_timeout_minutes == 30`; fix the "six labels" docstring.
- `test_definition.py`: `test_accepted_without_queued_and_busy` excludes all four bot IDs; add
  `QUEUED_AUTO_LABEL_ID` / `BUSY_AUTO_LABEL_ID` in `ACCEPTED_LABEL_IDS` and `ID_TO_NAME`.
- `tests/docs/test_workflow_matrix.py` needs no change; it must pass with the new cards.

## DATA

No new structures; two label IDs and their names.
