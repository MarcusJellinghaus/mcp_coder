# Step 5: vscodeclaude starts and restarts no session for a natively blocked issue

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_5.md`). Implement step 5 only.
> Write the tests first, then the code. Run `run_format_code`, then pylint, pytest (unit markers,
> `-n auto`), mypy and lint-imports. Fix until all pass. Produce exactly one commit.

## WHERE

- `src/mcp_coder/workflows/vscodeclaude/issues.py`
- `src/mcp_coder/workflows/vscodeclaude/session_restart.py`
- `tests/workflows/vscodeclaude/test_issues_eligibility.py`
- `tests/workflows/vscodeclaude/test_session_restart_issue_status.py`

## WHAT

- `_is_issue_eligible(issue, human_action_labels, ignore_labels_set, github_username) -> bool`:
  also False for an open native blocker. Update its docstring ("no ignore labels, no open native
  blocker"), and the "Filters for" lists in `_filter_eligible_vscodeclaude_issues` /
  `get_eligible_vscodeclaude_issues` ("No ignore_labels and no open native blocker").
- `restart_closed_sessions(...)`: the ignore-label check in the loop also skips a natively
  blocked issue.

## HOW

- `issues.py`: add `ignore_reason` to the existing
  `from ...workflow_utils.issue_helpers import ...` line. Replace
  `if get_matching_ignore_label(issue["labels"], ignore_labels_set): return False`
  with `if ignore_reason(issue, ignore_labels_set) is not None: return False`.
  `get_matching_ignore_label` stays (used by `assessment.py`).
- `session_restart.py`: add `ignore_reason` to the existing `issue_helpers` import; drop
  `get_matching_ignore_label` from the `.issues` import. Replace the block:

```python
# Check if issue has an ignore label (blocked/wait) or an open native blocker
blocked_reason = ignore_reason(issue, ignore_labels)
if blocked_reason:
    logger.info(
        "Skipping blocked session for issue #%d (%s)", issue_number, blocked_reason
    )
    continue
```

- This loop check matters on the individual-fetch path: the assessment (step 7) already turns a
  natively blocked RESTART into HOLD when it reads the same cached issue.

## ALGORITHM

```
_is_issue_eligible:
    exactly one human_action label, else False
    if ignore_reason(issue, ignore_labels_set) is not None: return False
    return github_username in issue["assignees"]
```

## DATA

Return values unchanged.

## TESTS (written first)

`test_issues_eligibility.py`:
1. Parametrized over `BLOCKER_CASES`: `_is_issue_eligible(make_issue_data(labels=
   ["status-01:created", *extra_labels], assignees=["testuser"], **fields),
   {"status-01:created"}, {"blocked"}, "testuser") is (reason is None)`.

`test_session_restart_issue_status.py` (copy the setup of
`test_restart_closed_sessions_restarts_eligible_issues`: patched sessions file, configured repos,
`regenerate_session_files`, `launch_vscode`, `_prepare_restart_branch`, `patch_branch_cache`):
2. Parametrized over `BLOCKER_CASES`: a RESTART assessment (`make_assessment(folder)`) paired on
   purpose with a cached issue `make_issue_data(number=101, labels=["status-04:plan-review",
   *extra_labels], url="", **fields)`. `len(result) == (0 if reason else 1)`. Note in the test
   docstring that the pairing stands for the individual-fetch path.

## Commit message

`feat(vscodeclaude): no new or restarted session for natively blocked issues`
