# Step 3: Label line with a level argument; OUTPUT for final and failure labels

## LLM prompt

Read `pr_info/steps/summary.md` (sections "Shared lines get a level argument"
and "No duplicates"), then implement `pr_info/steps/step_3.md`. Tests first
(`tests/workflow_utils/test_label_transitions_levels.py`), then the code.
Run the checks listed in the summary; one commit.

## WHERE

- `src/mcp_coder/workflow_utils/label_transitions.py`
- `src/mcp_coder/workflow_utils/failure_handling.py`
- `src/mcp_coder/workflows/create_pr/post_creation.py` (`apply_post_creation_label`)
- `src/mcp_coder/workflows/create_plan/prerequisites.py` (`update_success_label`)
- New test file: `tests/workflow_utils/test_label_transitions_levels.py`

## WHAT

```python
def update_workflow_label(
    issue_manager: IssueManager,
    from_label_id: str,
    to_label_id: str,
    branch_name: str | None = None,
    validated_issue_number: int | None = None,
    log_level: int = logging.INFO,
) -> bool: ...
```

## HOW

- `update_workflow_label`: the success line becomes
  `logger.log(log_level, "Successfully updated issue #%s label: %s → %s", issue_number, from_label_name, to_label_name)`.
  The text must stay byte-identical (`tools/jenkins_watch.py` matches it).
  Document `log_level` in the docstring.
- `apply_final_label` passes `log_level=OUTPUT` (import `OUTPUT` from
  `mcp_coder.utils.log_utils`).
- `handle_workflow_failure` (its "Set failure label" block) passes `log_level=OUTPUT`.
- `pr_health/checks.py` `_escalate` is not changed (keeps INFO).
- Remove the duplicate workflow lines now covered by the shared OUTPUT line:
  - `post_creation.py` `apply_post_creation_label`: `Updating GitHub issue label...`
    and `✓ Issue label updated: pr_creating → %s`.
  - `create_plan/prerequisites.py` `update_success_label`:
    `Updating GitHub issue label...` and `✓ Issue label updated: planning → …`.
  Keep the rest of both functions as is.

## ALGORITHM

None beyond passing the level through.

## DATA

Return values unchanged.

## Tests (`tests/workflow_utils/test_label_transitions_levels.py`)

Mock `IssueManager.transition_issue_label` → True, label config via the real
`labels.json` lookups or patched `load_labels_config` / `build_label_lookups`
(see existing tests of `update_workflow_label` for the pattern).

- `update_workflow_label(..., validated_issue_number=5)` logs the success line at INFO.
- `apply_final_label(...)` logs it at OUTPUT.
- `handle_workflow_failure(..., update_issue_labels=True)` logs it at OUTPUT.
- The message text equals `Successfully updated issue #5 label: <from> → <to>`.
- PR-health escalation: `pr_health/checks.py` `_escalate` (driven with the
  mocks of the existing `tests/workflows/pr_health/` tests) logs the
  `Successfully updated issue #N label:` record at INFO, and no record of it at
  OUTPUT. Put this test in the existing `tests/workflows/pr_health/test_checks.py`
  (it calls `pr_health/checks.py`).

Update existing tests of `apply_post_creation_label` / `update_success_label`
that assert the removed lines.
