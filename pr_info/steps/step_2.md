# Step 2: Coordinator skips natively blocked issues

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_2.md`). Implement step 2 only.
> Write the tests first, then the code. Run `run_format_code`, then pylint, pytest (unit markers,
> `-n auto`), mypy and lint-imports. Fix until all pass. Produce exactly one commit.

## WHERE

- `src/mcp_coder/cli/commands/coordinator/core.py`
- `tests/cli/commands/coordinator/test_core_eligibility.py`

## WHAT

No new functions. Two existing functions change one check each:

- `_filter_eligible_issues(issues: list[IssueData]) -> list[IssueData]` (cached-issue path)
- `get_eligible_issues(issue_manager: IssueManager, log_level: str = "INFO") -> list[IssueData]`
  (fallback when the cache fails)

## HOW

- Import: `from ....workflow_utils.issue_helpers import ignore_reason`.
- In both functions replace
  `if any(label.lower() in ignore for label in issue["labels"]): continue`
  with
  `if ignore_reason(issue, ignore) is not None: continue`.
- Keep the existing `ignore = {name.lower() ...}` sets. Update the comment above the check to
  "Skip if it has an ignore label (compared ignoring case) or an open native blocker".

## ALGORITHM

```
for issue in issues:
    skip unless open (cached path only) and exactly one bot_pickup label
    if ignore_reason(issue, ignore) is not None: skip
    eligible.append(issue)
```

## DATA

Return values unchanged: eligible issues in input order.

## TESTS (written first)

Use the existing `@patch("mcp_coder.cli.commands.coordinator.core.load_labels_config")` pattern
with config `{"workflow_labels": [{"name": "status-02:awaiting-planning", "category":
"bot_pickup"}], "ignore_labels": [{"name": "blocked"}]}`.

1. `TestFilterEligibleIssues`: parametrized over `BLOCKER_CASES` (from `tests.github_factories`).
   Issue: `make_issue_data(number=1, labels=["status-02:awaiting-planning", *extra_labels],
   **fields)`. Assert the result is `[]` when `reason is not None`, else the issue's number.
2. `TestGetEligibleIssues`: same parametrization, also patching
   `mcp_coder.cli.commands.coordinator.core.IssueManager`; the mock instance's `list_issues`
   returns the one issue. Same assertion.

## Commit message

`feat(coordinator): skip issues with open native blockers`
