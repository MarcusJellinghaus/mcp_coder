# Step 1 — Move `build_cached_issues_by_repo` and its tests to `issue_cache`

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_1.md`), plus
> `.claude/knowledge_base/refactoring_principles.md`. Implement this step as a
> **pure move**: move whole top-level statements by hand, change nothing inside them
> except the edits listed under "Allowed edits" below. Do not use `move_symbol` (it
> rewrites call sites to module-qualified names, which breaks the existing `cycle.`
> patches). Produce exactly one commit.

## Precondition

Before editing, run collect-only on `tests/workflows/vscodeclaude` and record the
per-file counts and the total. If `test_cycle.py` does not collect exactly 14 tests, or
`build_cached_issues_by_repo` is not defined in
`src/mcp_coder/workflows/vscodeclaude/cycle.py`, write one line to
`pr_info/.blocked.txt` and stop.

## WHERE

| File | Action |
|------|--------|
| `tests/workflows/vscodeclaude/test_issue_cache.py` | create |
| `src/mcp_coder/workflows/vscodeclaude/issue_cache.py` | create |
| `src/mcp_coder/workflows/vscodeclaude/cycle.py` | modify |
| `src/mcp_coder/workflows/vscodeclaude/__init__.py` | modify |
| `src/mcp_coder/hub/core/sources/issue_cache.py` | modify |
| `src/mcp_coder/hub/core/warn_once.py` | modify (docstring) |
| `tests/workflows/vscodeclaude/test_cycle.py` | modify |
| `tests/hub/core/test_warn_once.py` | modify (constant) |

## WHAT

Moved function, signature unchanged:

```python
def build_cached_issues_by_repo(
    repo_names: list[str],
    sessions: list[VSCodeClaudeSession] | None = None,
    force_refresh: bool = False,
    extra_issues: Mapping[str, Collection[int]] | None = None,
) -> tuple[dict[str, dict[int, IssueData]], set[str]]: ...
```

Moved test classes, bodies unchanged (8 tests):
`TestBuildCachedIssuesRateLimit`, `TestBuildCachedIssuesForceRefresh`,
`TestBuildCachedIssuesExtraIssues`.

## HOW

### 1. Tests first — `tests/workflows/vscodeclaude/test_issue_cache.py` (new)

```python
"""Tests for the vscodeclaude issue-cache builder."""

from unittest.mock import MagicMock

import pytest

from mcp_coder.mcp_workspace_github import GitHubRateLimitError
from mcp_coder.workflows.vscodeclaude.issue_cache import build_cached_issues_by_repo
from tests.workflows.vscodeclaude.test_cycle import _rest_rate_limit, _session

_MOD = "mcp_coder.workflows.vscodeclaude.issue_cache"

# <the three classes, cut verbatim from test_cycle.py>
```

`_MOD` now points at `issue_cache`, so every `load_repo_config`, `IssueManager` and
`get_all_cached_issues` patch in the moved classes follows the function at once.
`test_cycle.py` has no `pytestmark` and no autouse fixtures, so nothing else is copied.

### 2. `tests/workflows/vscodeclaude/test_cycle.py`

- Remove the three classes (they now live in `test_issue_cache.py`).
- Remove `build_cached_issues_by_repo` from the `...vscodeclaude.cycle import (...)` block.
- Keep `_rest_rate_limit`, `_session`, `_MOD`, `GithubException`, `MagicMock`, `pytest` (still used).
- Docstring → `"""Tests for the vscodeclaude launch cycle and status collection."""`

### 3. `src/mcp_coder/workflows/vscodeclaude/issue_cache.py` (new)

```python
"""Issue-cache builder for vscodeclaude: cached issues per configured repo.

Rate limits are re-raised; any other failure of a repo is logged and the repo
is reported in ``failed_repos``.
"""

import logging
from collections import defaultdict
from collections.abc import Collection, Mapping
from typing import Any

from ...mcp_workspace_github import (
    IssueData,
    IssueManager,
    RepoIdentifier,
    get_all_cached_issues,
)
from ...utils.repo_config import load_repo_config
from ...utils.user_config import get_cache_refresh_minutes
from ...workflow_utils.rate_limit import raise_if_rate_limited
from .config import repo_full_name_from_url
from .types import VSCodeClaudeSession

logger = logging.getLogger(__name__)

# <build_cached_issues_by_repo, cut verbatim from cycle.py>
```

### 4. `src/mcp_coder/workflows/vscodeclaude/cycle.py`

- Remove the `build_cached_issues_by_repo` definition.
- Remove imports used only by it: `defaultdict`, `Mapping`, `IssueManager`,
  `RepoIdentifier`, `get_all_cached_issues`, `get_cache_refresh_minutes`,
  `raise_if_rate_limited`.
- Keep `Collection`, `Any`, `NamedTuple`, `Path`, `GitHubRateLimitError`, `IssueData`,
  `load_repo_config`, `repo_full_name_from_url`, `as_rate_limit` (still used).
- Add, among the relative imports: `from .issue_cache import build_cached_issues_by_repo`
  (name-bound; call sites in `run_launch_cycle` and `collect_status` stay unchanged).
- Docstring second paragraph: `The cleanup → restart → apply → launch cycle and the
  status data gathering. ...` (drop "the issue-cache builder").

### 5. `src/mcp_coder/workflows/vscodeclaude/__init__.py`

Take `build_cached_issues_by_repo` out of the `from .cycle import (...)` block and add
`from .issue_cache import build_cached_issues_by_repo` next to it. `__all__` unchanged.

### 6. `src/mcp_coder/hub/core/sources/issue_cache.py`

```python
from mcp_coder.workflows.vscodeclaude.issue_cache import build_cached_issues_by_repo
```

replaces the `...vscodeclaude.cycle import build_cached_issues_by_repo` line (keep isort order).

### 7. Logger name edits (allowed by the issue)

- `src/mcp_coder/hub/core/warn_once.py` module docstring: "The vscodeclaude ``cycle`` and
  ``issues`` loggers of the ``issue_cache`` path" → "The vscodeclaude ``issue_cache`` and
  ``issues`` loggers of the ``issue_cache`` path".
- `tests/hub/core/test_warn_once.py`:
  `CYCLE_LOGGER = "mcp_coder.workflows.vscodeclaude.issue_cache"`.

### Allowed edits (nothing else)

Moves, import statements, the `_MOD` value in the new test file, the four docstring /
constant edits above. Do not touch `session_restart._build_cached_issues_by_repo` or any
`vscodeclaude.cycle.*` patch string outside the moved classes.

## ALGORITHM

No new logic. Edit order:

```
collect-only baseline on tests/workflows/vscodeclaude
create test_issue_cache.py (cut classes from test_cycle.py)  -> import fails (red)
create issue_cache.py (cut function from cycle.py), fix cycle.py imports -> green
update __init__.py and hub/core/sources/issue_cache.py imports
apply the warn_once docstring and CYCLE_LOGGER edits
verify (see below), format, commit
```

## DATA

Return value unchanged: `(cached_issues_by_repo: dict[str, dict[int, IssueData]], failed_repos: set[str])`.

## Verification (acceptance criteria of #1781)

- Collect-only on `tests/workflows/vscodeclaude`: `test_cycle.py` 6 + `test_issue_cache.py` 8
  == 14 before; folder total equal to the baseline.
- `check_file_size(max_lines=650)` passes for `cycle.py`, `issue_cache.py` and the touched test files.
- Compact diff against the base branch shows only moves, imports, the `_MOD` value and the
  allowed docstring / constant edits.
- mypy, ruff, pytest (unit), pylint, vulture, lint-imports and tach pass.

## Commit

`refactor(vscodeclaude): move build_cached_issues_by_repo to issue_cache (#1781)`
