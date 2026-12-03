# Step 3: Issue stats filter natively blocked issues and count them

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_3.md`). Implement step 3 only.
> Write the tests first, then the code. Run `run_format_code`, then pylint, pytest (unit markers,
> `-n auto`), mypy and lint-imports. Fix until all pass. Produce exactly one commit.

## WHERE

- `src/mcp_coder/cli/commands/coordinator/issue_stats.py`
- `tests/cli/commands/coordinator/test_issue_stats.py`
- `tests/cli/commands/coordinator/test_issue_stats_cli.py`

## WHAT

- `filter_ignored_issues(issues: list[IssueData], ignore_labels: list[str]) -> list[IssueData]`:
  signature and list return unchanged; also drops issues with an open native blocker. Remove the
  early `if not ignore_labels: return issues`, so the native check runs with an empty list.
  Update its docstring.
- `execute_coordinator_issue_stats(args)`: the existing INFO line gains a native-only count.

## HOW

- Import: `from ....workflow_utils.issue_helpers import BLOCKED_BY_DEPENDENCY, ignore_reason`.
- `ignore_reason` lower-cases the `list[str]` itself; drop the local `ignore_set`.
- The INFO line's guard changes from `if ignore_labels:` to `if ignore_labels or native:`.

## ALGORITHM

```
filter_ignored_issues: return [i for i in issues if ignore_reason(i, ignore_labels) is None]

execute_coordinator_issue_stats:
    filtered = filter_ignored_issues(issues, ignore_labels)
    native = sum(ignore_reason(i, ignore_labels) == BLOCKED_BY_DEPENDENCY for i in issues)
    if ignore_labels or native:
        labelled = len(issues) - len(filtered) - native
        logger.info(f"Filtered to {len(filtered)} issues (ignored {labelled} with labels: {ignore_labels}, {native} blocked by dependency)")
```

An issue with both a label and a native blocker counts under labels: `ignore_reason` returns
the label for it.

## DATA

Log line format:
`Filtered to N issues (ignored M with labels: [...], K blocked by dependency)`

## TESTS (written first)

`test_issue_stats.py`:
1. Parametrized over `BLOCKER_CASES`: `filter_ignored_issues([issue], ["blocked"])` is `[]` when
   `reason is not None`, else `[issue]`.
2. Empty label list: `filter_ignored_issues([native_blocked, free], [])` returns `[free]`.

`test_issue_stats_cli.py` (reuse the `TestExecuteCoordinatorIssueStats` mocks and
`test_labels_config` fixture; use `caplog` at INFO for
`mcp_coder.cli.commands.coordinator.issue_stats`):
3. Issues: one labelled `on hold`, one native-only (`blocked_by_open=1`), one with both, one free.
   The log contains `Filtered to 1 issues (ignored 2 with labels: ['on hold', 'wontfix'], 1 blocked by dependency)`.
4. Config with `"ignore_labels": []` and one native-only issue: the line is logged
   (`ignored 0 with labels: [], 1 blocked by dependency`).
5. Config with `"ignore_labels": []` and no blocked issue: no `Filtered to` line.

## Commit message

`feat(issue-stats): skip and count issues with open native blockers`
