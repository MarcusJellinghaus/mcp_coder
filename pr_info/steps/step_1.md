# Step 1 — Map `is_branch_linked_to_issue` over `check_linked_branch`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_1.md`) exactly.
> Write the tests first and make sure they pass against the current implementation. That proves
> the behaviour is preserved. Then add the shim re-exports and replace the function body. Run
> pylint, mypy, pytest (fast unit markers, `-n auto`), lint-imports, tach and vulture. Run the
> formatter. Produce exactly one commit. Do not edit `pr_info/TASK_TRACKER.md`.

## Precondition

`mcp_workspace.checks.linked_branch` must be importable in the project environment. Check it with
`mcp__mcp-tools-py__get_library_source("mcp_workspace.checks.linked_branch.check_linked_branch")`.
If it is missing, write one line to `pr_info/.blocked.txt` (e.g. `mcp_workspace.checks.linked_branch
missing in environment; refresh mcp-workspace`) and stop. Do not add a local fallback.

## 1. Tests first — `tests/workflow_utils/test_branch_linkage.py`

**WHAT:** replace the four tests of `TestIsBranchLinkedToIssue` with one parametrised method.
Keep the module docstring, `LOGGER_NAME`, `_manager` and the class.

```python
B = "123-feature"

@pytest.mark.parametrize(
    ("lookup", "expected", "level", "text"),
    [
        pytest.param(([B], []), True, logging.INFO, "linked branch", id="one-linked-is-branch"),
        pytest.param((["other"], []), False, logging.WARNING, "not linked", id="one-linked-other-no-pr"),
        pytest.param((["other"], [ClosingPRRef(42, B)]), True, logging.INFO, "#42", id="one-linked-other-branch-heads-pr"),
        pytest.param((["other", B], []), True, logging.INFO, "linked branch", id="many-linked-branch-among"),
        pytest.param((["a", "b"], [ClosingPRRef(42, B)]), True, logging.INFO, "#42", id="many-linked-branch-heads-pr"),
        pytest.param((["a", "b"], []), False, logging.WARNING, "Linked branches: ['a', 'b'], closing PRs: []", id="many-linked-no-match"),
        pytest.param(([], []), False, logging.WARNING, "not linked", id="none-linked-no-pr"),
        pytest.param(([], [ClosingPRRef(42, B)]), True, logging.INFO, "#42", id="none-linked-branch-heads-pr"),
        pytest.param(([], [ClosingPRRef(42, "other-branch")]), False, logging.WARNING, "not linked", id="none-linked-pr-other"),
        pytest.param(None, None, logging.ERROR, "Could not determine linkage", id="lookup-failed"),
    ],
)
def test_verdict(
    self,
    lookup: tuple[list[str], list[ClosingPRRef]] | None,
    expected: bool | None,
    level: int,
    text: str,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Each row of mcp-workspace#457's verdict table maps to the same bool | None as before."""
```

**Body:**
1. `manager = _manager(lookup)`
2. Under `caplog.at_level(logging.INFO, logger=LOGGER_NAME)`, call
   `result = is_branch_linked_to_issue(manager, 123, B)`.
3. Assert `result is expected`.
4. Assert that some record has `levelno == level` and `text in getMessage()`.
5. Assert `manager.get_linked_branch_and_closing_prs_or_none.assert_called_once_with(123)`.

**Coverage:** the 10 rows include the 4 original tests (rows 1, 8, 9, 10), so no test case is
lost. Mock only `get_linked_branch_and_closing_prs_or_none` and let the real
`check_linked_branch` run. Do **not** patch `check_linked_branch`.

Run this test file now. All 10 cases must pass against the *current* implementation.

## 2. Shim — `src/mcp_coder/mcp_workspace_github.py`

**HOW (imports):** add them near the existing `get_github_token` import, with a short comment
saying why they come from `mcp_workspace.checks`. The reason: the linked-branch check for an
explicit issue, and `workflow_utils` can't import `mcp_coder.checks`.

```python
from mcp_workspace.checks.branch_status_rendering import LinkedBranchStatus
from mcp_workspace.checks.linked_branch import check_linked_branch
```

**`__all__`:** add `"check_linked_branch"` and `"LinkedBranchStatus"` to the existing `# Issues`
group.

**Module docstring:** replace the line "All symbols are re-exported from
mcp_workspace.github_operations." with:

```
Most symbols come from mcp_workspace.github_operations; the exceptions are
get_github_token (mcp_workspace.config), set_traffic_log_context
(mcp_workspace.traffic_log), and check_linked_branch / LinkedBranchStatus
(mcp_workspace.checks).
```

**`tests/test_mcp_workspace_github_smoke.py`:** `assert len(__all__) == 48` → `== 50`.

**`tach.toml`:** in the `mcp_coder.mcp_workspace_github` module block, change the comment
`# GitHub operations shim. Wraps mcp_workspace.github_operations.` to
`# GitHub operations shim. Wraps mcp_workspace.github_operations, plus config,`
`# traffic_log and checks (linked-branch check).`
Leave `depends_on = []` and the second comment line as they are.

## 3. Mapping — `src/mcp_coder/workflow_utils/branch_linkage.py`

**WHAT:** the signature is unchanged:
`is_branch_linked_to_issue(branch_manager: IssueBranchManager, issue_number: int, branch_name: str) -> bool | None`.
Keep `__all__`, `logger` and the module docstring.

**HOW:** change the import to
`from mcp_coder.mcp_workspace_github import IssueBranchManager, LinkedBranchStatus, check_linked_branch`.
In the docstring, keep the text and add one sentence after the first paragraph:
"The matching is done by mcp-workspace's `check_linked_branch`; this function maps its result."

**ALGORITHM:**
```
check = check_linked_branch(branch_manager, issue_number, branch_name)
if check.state is LinkedBranchStatus.UNKNOWN: logger.error(<today's text>); return None
if branch_name in check.linked_branches: logger.info(<today's text>); return True
pr = check.matching_closing_pr
if pr is not None: logger.info(<today's text, pr.number>); return True
logger.warning(<today's text, list(check.linked_branches), [f"#{p.number}" for p in check.closing_prs]>); return False
```

Keep the log texts character for character, f-strings included:
- ERROR: `Could not determine linkage for issue #{issue_number}`
- INFO: `Branch {branch_name} is a linked branch of issue #{issue_number}`
- INFO: `Branch {branch_name} is the head of closing PR #{pr.number} for issue #{issue_number}`
- WARNING: `Branch {branch_name} is not linked to issue #{issue_number}: no linked branch or open closing PR matches (a PR without 'Closes #{issue_number}' is not detected). Linked branches: {list(check.linked_branches)}, closing PRs: {[f'#{pr.number}' for pr in check.closing_prs]}`

**DATA:**
- Returns `True` (linked), `False` (not linked), or `None` (lookup failed).
- `LinkedBranchCheck` fields used: `state`, `linked_branches` (tuple), `matching_closing_pr`,
  `closing_prs` (tuple).
- No branch-matching logic remains in this module.

## 4. Verify and commit

- Run `run_pylint_check` and `run_mypy_check`.
- Run `run_pytest_check` with `-n auto` and the fast-unit marker expression from CLAUDE.md. The
  caller tests must pass unchanged: `tests/workflow_steps/test_merge.py`,
  `tests/workflow_utils/test_label_transitions.py`,
  `tests/workflows/create_pr/test_workflow_helpers.py` and
  `tests/workflows/{fix_ci,fix_conflict,implement}/test_output_lines.py`.
- Run `run_lint_imports_check`, `run_tach_check` and `run_vulture_check`.
- Run `run_format_code`, then make one commit with `git_commit(paths=[...the 5 files...])`. For
  example: `refactor(workflow_utils): map branch linkage over check_linked_branch (#1612)`.
