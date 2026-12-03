# Step 4: PR health skips natively blocked issues

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_4.md`). Implement step 4 only.
> Write the tests first, then the code. Run `run_format_code`, then pylint, pytest (unit markers,
> `-n auto`), mypy and lint-imports. Fix until all pass. Produce exactly one commit.

## WHERE

- `src/mcp_coder/workflows/pr_health/checks.py`
- `tests/workflows/pr_health/test_checks_selection.py`

## WHAT

`check_pr_health(repo_name, repo_config, all_cached_issues) -> None`: the selection also excludes
issues with an open native blocker.

## HOW

- Import: `from ...workflow_utils.issue_helpers import ignore_reason`.
- In the `pr_issues` comprehension, replace
  `and not any(label.lower() in ignore for label in issue["labels"])`
  with
  `and ignore_reason(issue, ignore) is None`.
- Docstring: "Selected are open issues carrying the ``status-10:pr-created`` label, no
  ``ignore_labels`` label (compared ignoring case) and no open native blocker, regardless of
  assignee and of other ``status-*`` labels."
- Update the test module docstring's selection sentence the same way.

## ALGORITHM

```
pr_issues = [i for i in all_cached_issues
             if i["state"] == "open" and PR_CREATED_LABEL in i["labels"]
             and ignore_reason(i, ignore) is None]
```

## DATA

Unchanged (returns `None`; side effects only).

## TESTS (written first)

In `test_checks_selection.py`: `_setup` patches `load_labels_config` only in
`label_transitions`, so `check_pr_health` reads the bundled `labels.json`, whose ignore labels
include `blocked` (this is how `test_issue_with_ignore_label_is_not_checked` works). No extra
config patching is needed. Then:

1. Parametrized over `BLOCKER_CASES`: issue
   `make_issue_data(number=6, title="PR Created Issue", labels=["status-10:pr-created", *extra_labels], assignees=["testuser"], **fields)`;
   `_checked(...) is (reason is None)`.

## Commit message

`feat(pr-health): skip issues with open native blockers`
