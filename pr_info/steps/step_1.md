# Step 1 — Export `IssueIdentityMismatchError` through the shim

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step
(`pr_info/steps/step_1.md`) only. TDD: update the tests first, then the shim.
Run pylint, the fast pytest set (`-n auto`), mypy and lint-imports; all must
pass. Format the code and make exactly one commit.

## WHERE

- `src/mcp_coder/mcp_workspace_github.py`
- `tests/test_mcp_workspace_github_smoke.py`

## WHAT

- Add `IssueIdentityMismatchError` to the existing
  `from mcp_workspace.github_operations import (...)` block (alphabetical).
- Add `"IssueIdentityMismatchError"` to `__all__` in the `# Issues` group.

## HOW

Tests first in `tests/test_mcp_workspace_github_smoke.py`:

- `test_all_exports_defined`: `len(__all__) == 51`.
- New `test_issue_identity_mismatch_error_importable`: import from
  `mcp_coder.mcp_workspace_github`; assert it is in `__all__` and
  `issubclass(IssueIdentityMismatchError, ValueError)`.

## DATA

No new data structures. Note for later steps: it is a `ValueError` subclass,
so it must be caught before any generic `ValueError` handler.
