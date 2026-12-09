# Step 1 — Move `process_eligible_issues` to `eligible_launch.py` (one commit)

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md` exactly.
> This is a pure move (rules: `.claude/knowledge_base/refactoring_principles.md`):
> copy code verbatim, change only imports, patch-target strings, the listed
> boilerplate and the conftest line. Do not use `move_symbol` (see summary,
> "Approach"). Run the checks in section F, then make one commit.

Unit-test marker filter used below (`UNIT`):

```
"not git_integration and not claude_cli_integration and not copilot_cli_integration and not install_integration and not jenkins_integration and not langchain_integration and not llm_integration and not mlflow_integration and not setup_integration and not textual_integration and not hub_probe_integration and not hub_ui_integration and not integration"
```

## A. Preconditions

1. `src/mcp_coder/workflows/vscodeclaude/eligible_launch.py` must not exist, and `session_launch.py` must still define `process_eligible_issues`. Otherwise write one line to `pr_info/.blocked.txt` and stop.
2. Baseline count:
   `run_pytest_check(extra_args=["--collect-only", "-q", "tests/workflows/vscodeclaude/test_session_launch.py", "tests/workflows/vscodeclaude/test_session_launch_trust.py", "tests/workflows/vscodeclaude/test_session_launch_process_issues.py"])`
   The count is expected to be **39**. If it differs, write the new number down and use it as the target in F.3. Missing files → write one line to `pr_info/.blocked.txt` and stop.

## B. Source

### B.1 WHERE: new `src/mcp_coder/workflows/vscodeclaude/eligible_launch.py`

WHAT: `process_eligible_issues(repo_name, repo_config, vscodeclaude_config, max_sessions, current_count, all_cached_issues=None, skip_github_install=False, log_level=None, outcomes=None) -> list[VSCodeClaudeSession]` — signature, docstring and body copied **verbatim** from `session_launch.py`.

HOW: the file is this header, two blank lines, then the whole `def process_eligible_issues(...)` statement:

```python
"""Per-repo batch launch for VSCodeClaude.

Picks a repo's eligible issues (capacity, eligibility filter, existing-session
check, branch lookup) and starts each through ``prepare_and_launch_session``,
recording launch outcomes.
"""

import logging

from ...mcp_workspace_github import (
    BranchLookupCache,
    IssueBranchManager,
    IssueData,
    IssueManager,
    RepoIdentifier,
    get_all_cached_issues,
)
from ...utils.user_config import get_cache_refresh_minutes
from ...workflow_utils.issue_helpers import get_issue_status, lookup_branch
from ...workflow_utils.rate_limit import raise_if_rate_limited
from .config import (
    get_github_username,
    get_repo_full_name,
    load_repo_vscodeclaude_config,
)
from .issues import (
    _filter_eligible_vscodeclaude_issues,
    is_status_eligible_for_session,
    status_requires_linked_branch,
)
from .session_launch import prepare_and_launch_session
from .sessions import get_session_for_issue
from .types import (
    LaunchOutcome,
    VSCodeClaudeConfig,
    VSCodeClaudeSession,
    record_outcome,
)

logger = logging.getLogger(__name__)

__all__ = ["process_eligible_issues"]
```

ALGORITHM (unchanged, for orientation only):
```
if current_count >= max_sessions: record repo-level skip (if sink), return []
username, repo_full_name, IssueManager(repo_url); fetch cached issues unless given
filter eligible -> status-eligible -> no existing session
record repo-level skip when issues exceed available slots
for each issue in slots: lookup branch (BranchLookupCache), skip if required+missing,
    prepare_and_launch_session(...), record "started"; rate limit re-raised; cache saved in finally
```

DATA: returns `list[VSCodeClaudeSession]` of sessions started; appends `LaunchOutcome`s to `outcomes` when given.

### B.2 WHERE: `src/mcp_coder/workflows/vscodeclaude/session_launch.py`

- Delete the whole `def process_eligible_issues(...)` statement and the blank lines after it, so `prepare_and_launch_session` is followed by two blank lines and then `regenerate_session_files`.
- `__all__`: remove `"process_eligible_issues",`.
- Imports: remove the names only the moved function used:
  - from `...mcp_workspace_github`: `BranchLookupCache`, `IssueBranchManager`, `RepoIdentifier`, `get_all_cached_issues` (keep `BodyTrust`, `IssueData`, `IssueManager`)
  - the line `from ...utils.user_config import get_cache_refresh_minutes`
  - `lookup_branch` (keep `from ...workflow_utils.issue_helpers import get_issue_status`)
  - the line `from ...workflow_utils.rate_limit import raise_if_rate_limited`
  - from `.config`: `get_github_username`, `load_repo_vscodeclaude_config` (keep `get_repo_full_name`, `get_repo_short_name`)
  - the whole `from .issues import (...)` block
  - from `.sessions`: `get_session_for_issue` (keep `add_session`)
  - from `.types`: `LaunchOutcome`, `record_outcome` (keep `DEFAULT_PROMPT_TIMEOUT`, `RepoVSCodeClaudeConfig`, `VSCodeClaudeConfig`, `VSCodeClaudeSession`)
- Nothing else changes (the `_prepare_checkout` docstring about `session_launch.<name>` stays correct).

## C. Consumers (import lines only)

| File | Change |
|------|--------|
| `src/mcp_coder/workflows/vscodeclaude/cycle.py` | `from .session_launch import process_eligible_issues` → `from .eligible_launch import process_eligible_issues` (isort position after `.config`, before `.issues`) |
| `src/mcp_coder/workflows/vscodeclaude/__init__.py` | Remove `process_eligible_issues,` from the `# Session launch` block. Add a new block between the `# Detection (Windows / IO boundary)` block and the `# Helpers ...` block: `# Per-repo launch batch` then `from .eligible_launch import process_eligible_issues`. `__all__` stays unchanged. No other line changes. |
| `src/mcp_coder/hub/core/actions/sessions.py` | Replace the `session_launch` import block with `from mcp_coder.workflows.vscodeclaude.session_launch import launch_vscode` and add `from mcp_coder.workflows.vscodeclaude.eligible_launch import process_eligible_issues` (absolute, like the rest of the file). The call `process_eligible_issues(` stays unqualified — `tests/hub/core/actions/test_sessions.py` patches `sessions.process_eligible_issues`. |
| `tests/cli/commands/coordinator/test_vscodeclaude_cli.py` | Function-local import in `test_process_eligible_issues_at_capacity_log_is_debug`: `...vscodeclaude.session_launch import (` → `...vscodeclaude.eligible_launch import (` |

## D. Conftest

WHERE: `tests/workflows/vscodeclaude/conftest.py`, fixture `_trusted_body`.
After the existing `session_launch.IssueManager` `monkeypatch.setattr(...)` add:

```python
    monkeypatch.setattr(
        "mcp_coder.workflows.vscodeclaude.eligible_launch.IssueManager", MagicMock()
    )
```

Nothing else in the fixture changes.

## E. Tests

All classes and functions are moved verbatim; only imports, module docstrings and patch strings change.

### E.1 Rename
`move_file("tests/workflows/vscodeclaude/test_session_launch_process_issues.py", "tests/workflows/vscodeclaude/test_eligible_launch_branch.py")`

### E.2 New `tests/workflows/vscodeclaude/test_eligible_launch.py`
Header:

```python
"""Tests for process_eligible_issues: capacity, outcomes, trust and install flag."""

from typing import Any
from unittest.mock import MagicMock

import pytest

from mcp_coder.mcp_workspace_github import IssueData
from mcp_coder.workflows.vscodeclaude.eligible_launch import process_eligible_issues
from mcp_coder.workflows.vscodeclaude.types import LaunchOutcome
from tests.github_factories import make_issue_data
from tests.workflows.vscodeclaude.conftest import patch_branch_cache

LAUNCH = "mcp_coder.workflows.vscodeclaude.eligible_launch"
```

Body, in this order:
1. Cut `TestProcessEligibleIssuesMaxSessions` out of `test_eligible_launch_branch.py`.
2. Cut `TestProcessEligibleIssuesPrefetchedIssues` out of `test_eligible_launch_branch.py`.
3. Cut `TestProcessEligibleIssuesOutcomes` out of `test_eligible_launch_branch.py`.
4. Cut `TestProcessEligibleIssuesTrust` out of `test_session_launch_trust.py`.
5. A class `TestSkipGithubInstallThreading` with the same docstring as in `test_session_launch.py` (`"""Tests for skip_github_install parameter threading through session launch functions."""`), holding `test_process_eligible_issues_passes_skip_github_install`, which is cut out of that class in `test_session_launch.py`.

Then `edit_file(..., old_string="vscodeclaude.session_launch", new_string="vscodeclaude.eligible_launch", replace_all=True)` on this file. It covers the 8 literals of the skip test, including the `patch_branch_cache(monkeypatch, "...")` argument.

### E.3 `tests/workflows/vscodeclaude/test_eligible_launch_branch.py` (renamed file)
Now holds `TestProcessEligibleIssuesBranchRequirement` and `TestProcessEligibleIssuesBranchCache`.
- Module docstring → `"""Tests for process_eligible_issues branch requirements and the branch cache."""`
- Remove the now-unused `from mcp_coder.workflows.vscodeclaude.types import LaunchOutcome`. Keep the other imports (`logging`, `Any`, `MagicMock`, `pytest`, `BranchLookup`, `BranchLookupError`, `GitHubRateLimitError`, `IssueData`, `make_issue_data`, `patch_branch_cache`).
- `edit_file(..., old_string="vscodeclaude.session_launch", new_string="vscodeclaude.eligible_launch", replace_all=True)`. It covers the import line, `LAUNCH` and every literal target.

### E.4 Files that keep their tests
- `test_session_launch.py`: the skip test is gone (E.2). Remove `process_eligible_issues,` from the `session_launch` import and the line `from tests.workflows.vscodeclaude.conftest import patch_branch_cache`. Patch strings stay.
- `test_session_launch_trust.py`: the trust class is gone (E.2). Remove `process_eligible_issues,` from the `session_launch` import; change `from tests.workflows.vscodeclaude.conftest import make_session_at, patch_branch_cache` to `... import make_session_at`. `LAUNCH` stays `session_launch`.
- `test_rate_limit_reraise.py`: `from mcp_coder.workflows.vscodeclaude.session_launch import process_eligible_issues` → `...eligible_launch import process_eligible_issues`; `LAUNCH = "mcp_coder.workflows.vscodeclaude.session_launch"` → `...eligible_launch"` (used only by `TestProcessEligibleIssuesRateLimit`).
- `test_session_restart_branch_integration.py`: import line `...session_launch import process_eligible_issues` → `...eligible_launch import ...`. In `test_status_04_session_without_branch_skips_completely` only, change the 7 `"mcp_coder.workflows.vscodeclaude.session_launch..."` strings (`get_github_username`, `IssueManager`, the `patch_branch_cache` module argument, `get_all_cached_issues`, `_filter_eligible_vscodeclaude_issues`, `get_session_for_issue`, `load_repo_vscodeclaude_config`) to `eligible_launch`. The `session_launch.create_status_file` string in `test_full_session_lifecycle_status_01_to_04` stays.

## F. Checks

1. `run_format_code`.
2. `run_ruff_check`, `run_mypy_check`. Fix only imports (e.g. a name still needed or now unused).
3. Count: collect-only across `tests/workflows/vscodeclaude/test_eligible_launch.py`, `test_eligible_launch_branch.py`, `test_session_launch.py`, `test_session_launch_trust.py` → same number as A.2 (39).
4. Patch-target search (`search_files`, glob `tests/**/*.py`):
   - pattern `vscodeclaude\.session_launch\.(get_all_cached_issues|_filter_eligible_vscodeclaude_issues|get_session_for_issue|get_github_username|load_repo_vscodeclaude_config|BranchLookupCache|IssueBranchManager|RepoIdentifier|get_cache_refresh_minutes|lookup_branch|raise_if_rate_limited|record_outcome)` → no hits.
   - pattern `session_launch` in `tests/workflows/vscodeclaude/test_eligible_launch*.py` → no hits.
   - pattern `session_launch` in `test_rate_limit_reraise.py` → no hits; in `test_session_restart_branch_integration.py` → only the `create_status_file` string (line ~107).
   - pattern `patch_branch_cache\(` with a `session_launch` argument anywhere in `tests/` → no hits.
5. Targeted tests: `run_pytest_check(markers=[UNIT], extra_args=[<the 8 test files touched in C–E>])`, including `tests/hub/core/actions/test_sessions.py` and `tests/workflows/vscodeclaude/test_cycle.py`.
6. Full unit suite once: `run_pytest_check(markers=[UNIT])`.
7. `run_pylint_check`, `run_vulture_check`, `run_lint_imports_check`, `run_tach_check`.
8. `check_file_size(max_lines=650)`: none of these may be listed: `src/mcp_coder/workflows/vscodeclaude/session_launch.py`, `src/mcp_coder/workflows/vscodeclaude/eligible_launch.py`, `tests/workflows/vscodeclaude/test_eligible_launch.py`, `tests/workflows/vscodeclaude/test_eligible_launch_branch.py`, `tests/workflows/vscodeclaude/test_session_launch.py`, `tests/workflows/vscodeclaude/test_session_launch_trust.py`. Other files the tool lists are out of scope.
9. Compact diff (`git diff` via `mcp__mcp-workspace__git`, compact): only moved blocks, import lines, the new module header, the two test-module docstrings, the `__all__` edits, the `__init__.py` block, patch strings and the conftest line. Anything else → undo it.

## G. Commit

One commit with all files from sections B–E (pass `paths`, include the deleted/renamed test file).
Message: `refactor(vscodeclaude): move process_eligible_issues to eligible_launch`
