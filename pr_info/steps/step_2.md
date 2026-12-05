# Step 2 — the `status-01b:analysed-awaiting-blocker` label (no approval fields yet)

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md` exactly. Write the tests first, then add the label and the workflow-matrix card. No production Python changes are expected: the coordinator and vscodeclaude already hold the issue. The committed `.github/workflows/approve-command.yml` must stay byte-identical. Run format, pylint, mypy and the fast pytest set; all must pass. Make one commit.

## Goal

Add the label to `labels.json` with **no** `promotes_to` / `promotes_to_when_blocked` fields, so the generated `/approve` workflow doesn't change. Prove with tests that bots and sessions leave it alone while it's held, that a session opens once nothing holds it, and that an existing 01 session is cleaned up through the stale check.

## WHERE

- `src/mcp_coder/config/labels.json`: insert directly after the `status-01:created` entry
- `docs/processes-prompts/github_Issue_Workflow_Matrix.html`: new card after the 01 card in the "Planning" row
- Tests:
  - `tests/config/test_label_config.py`
  - `tests/cli/commands/test_define_labels.py`
  - `tests/cli/commands/test_define_labels_label_changes.py`
  - `tests/workflows/vscodeclaude/test_types.py`
  - `tests/workflows/coordinator/test_core_eligibility.py`
  - `tests/workflows/vscodeclaude/test_issues_eligibility.py`
  - `tests/workflows/vscodeclaude/test_assessment_issue_facts.py`

## DATA (`labels.json` entry)

```json
{
  "internal_id": "analysed_awaiting_blocker",
  "name": "status-01b:analysed-awaiting-blocker",
  "color": "34d399",
  "description": "Analysed while blocked; re-analyse once the blocker has merged",
  "category": "human_action",
  "vscodeclaude": {
    "emoji": "⏳",
    "display_name": "ANALYSED, AWAITING BLOCKER",
    "stage_short": "await-blocker",
    "commands": ["/issue_analyse_supervisor"],
    "color": "green"
  }
}
```

No `attention` field (waiting is calm, D-22). Leave `_get_status_priority()` unchanged.

## HTML card

Copy the structure of the 01 card (`label-card highlight-blue …`):
- step number `01b`
- `label-name` `status-01b:analysed-awaiting-blocker`
- the description above
- `<div class="auto-command">&#x25b6; Auto: <code>/issue_analyse_supervisor</code></div>` — shown only once no open native blocker and no ignore label remain
- manual / exit: `/issue_analyse_supervisor` → 02 (or stays at 01b while still blocked)
- badge `badge-human`, text "Waiting"

On the 01 card, change "→ 02" to "→ 02 / 01b (open native blocker)" for `/issue_analyse_supervisor` and `/issue_approve`.

## Tests (write first)

- `test_define_labels.py`: `test_load_workflow_labels_from_json` 48 → 49 (count and message). In `test_workflow_labels_names_from_json`, insert `"status-01b:analysed-awaiting-blocker"` after `"status-01:created"`.
- `test_define_labels_label_changes.py`: the three `47` → `48`, and the comment → "48 new labels (49 total - 1 existing)".
- `test_types.py`: `len(human_action_labels) == 35`.
- `test_label_config.py`: new `test_analysed_awaiting_blocker_label_definition`. On the bundled config, find the label by `internal_id == "analysed_awaiting_blocker"` and assert:
  - the name
  - `category == "human_action"`
  - `"failure" not in label`
  - `"attention" not in label`
  - `vscodeclaude.commands == ["/issue_analyse_supervisor"]`
  - `vscodeclaude.display_name == "ANALYSED, AWAITING BLOCKER"`
  - `len(description) <= 100`

  Also call `validate_labels_config(config)`.
- `test_core_eligibility.py`, new test (no `load_labels_config` patch, so the bundled config is used): `_filter_eligible_issues()` returns `[]` for open issues labelled `status-01b:analysed-awaiting-blocker` in three cases — no blocker, `blocked_by_open=1`, and `blocked_by_open=0`.
- `test_issues_eligibility.py`, using the bundled config (no `_load_labels_config` patch) and `make_issue_data(labels=["status-01b:analysed-awaiting-blocker", *extra], assignees=["testuser"], **fields)`:
  - parametrised held cases → `_filter_eligible_vscodeclaude_issues([issue], "testuser") == []`: `{"blocked_by_open": 1}`; extra label `"blocked"`; extra label `"wait"`
  - unheld cases (`{}`, `{"blocked_by_open": 0, "blocked_by_total": 1}`) → returns the issue
  - separate test: `get_vscodeclaude_config("status-01b:analysed-awaiting-blocker")["commands"] == ["/issue_analyse_supervisor"]` (import from `mcp_coder.workflows.vscodeclaude.config`)
- `test_assessment_issue_facts.py`, new test with the real `is_session_stale` (`cached_for_stale_check` avoids API calls). Build a session with `make_session()` and set `session["status"] = "status-01:created"`.
  - Issue labels `["status-01b:analysed-awaiting-blocker"]`, `assignees=["testuser"]`, `blocked_by_open=1`. `_produce_issue_facts(session, issue, github_username="testuser", ignore_labels={"blocked"}, cached_for_stale_check={42: issue})` gives `is_ineligible is False` and `is_stale is True`. Then `decide(make_inactive(), assess_issue_state(facts), NO_FLIP, "Clean", False)` gives `SessionAction.DELETE` with `"stale (status-01b:analysed-awaiting-blocker)"` in the reason.
  - Same session with the issue at `status-02:awaiting-planning`: `is_ineligible is True`, and `decide` also gives `SessionAction.DELETE`. Both paths delete.

  Import `decide` from `mcp_coder.workflows.vscodeclaude.assessment`, and `make_inactive` / `NO_FLIP` from `tests.workflows.vscodeclaude.conftest`.

`tests/docs/test_workflow_matrix.py` and `TestGeneratedWorkflowsConsistency` must pass without changes to those test files.
