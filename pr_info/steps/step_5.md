# Step 5 — `status-99:merged` label description

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_5.md`) only.
One commit.

## WHERE

- `src/mcp_coder/config/labels.json`
- `docs/processes-prompts/github_Issue_Workflow_Matrix.html`

## WHAT

Change the description of `status-99:merged` (internal id `merged`) from
"PR merged automatically after CI passed" to "PR merged" in both files. Nothing else changes.

## HOW

Existing GitHub labels get the new description only when `gh-tool define-labels` runs for the
repo; no code change for that.

## ALGORITHM

none

## DATA

none

## TESTS

- No new tests. Run the label and docs tests that read these files, e.g.
  `tests/docs/test_workflow_matrix.py`, `tests/config/test_label_config_bundled.py`,
  `tests/config/test_label_names_match.py`; fix any expectation that pins the old text.
- Integration tests: none.
