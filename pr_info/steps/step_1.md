# Step 1 — Move the alert gate and the finish functions out of `merge.py`

Read `pr_info/steps/summary.md` first. One commit: source move + consumer imports + every patch
retarget + docs. Tests break between these parts, so they cannot be split.

## LLM prompt

> Implement step 1 of `pr_info/steps/summary.md` as described in `pr_info/steps/step_1.md`.
> This is a pure move (issue #1693): follow `.claude/knowledge_base/refactoring_principles.md`.
> Move whole top-level statements by hand, change nothing inside them, write each new module's
> header once, then update imports and patch targets exactly as listed. Do not touch
> `test_merge_helpers.py`'s gate tests beyond the retarget listed here (they move in step 2).
> Run the checks listed under "Checks" and make one commit.

## Preconditions

- Before editing, run the baseline (see "Checks", targeted pytest) and note the passed count.
- If the baseline fails, or any symbol listed under WHAT is missing from
  `src/mcp_coder/workflow_steps/merge.py`, or `merge_alerts.py` / `merge_finish.py` already exist:
  write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- Create `src/mcp_coder/workflow_steps/merge_alerts.py`
- Create `src/mcp_coder/workflow_steps/merge_finish.py`
- Modify `src/mcp_coder/workflow_steps/merge.py` and the consumers / tests / docs listed below.

## WHAT — symbols moved (signatures unchanged)

`merge_alerts.py`, in this order (same order as in `merge.py`):
```python
AlertVerdict = Literal["clear", "alerts", "check_failed", "rate_limited"]

@dataclass(frozen=True)
class AlertGateResult:  # verdict, detail, feedback, rate_limit_reset
    ...

@log_phase("code_scanning_wait")
def _wait_for_code_scanning(target: Target, pr_number: int, sha: str) -> str | None: ...

def run_alert_gate(target: Target, pr_number: int, sha: str) -> AlertGateResult: ...
```

`merge_finish.py`, in this order:
```python
_EXIT_1_LABELS = frozenset({"pr_merge_conflict", "merge_failed"})

def finish_merge_outcome(target: Target, outcome: MergeOutcome, *, from_label_id: str,
    issue_number: int | None, update_issue_labels: bool, post_issue_comments: bool,
) -> tuple[int, bool]: ...

def finish_auto_merge(project_dir: Path, outcome: MergeOutcome, *, from_label_id: str,
    issue_number: int | None, update_issue_labels: bool, post_issue_comments: bool,
) -> int: ...
```

Everything else stays in `merge.py` (incl. `_alert_check_failed`, `_check_alert_gate`).

## HOW — module headers

`merge_alerts.py` (absolute imports, like the rest of `workflow_steps`):
```python
"""Code-scanning alert gate shared by auto-merge and gh-tool merge-pr.

Waits for the CodeQL run on the PR's head ref, then reads the PR's code-scanning
alerts and returns a verdict that each caller maps to its own result.
"""

import logging
import time
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from mcp_coder.mcp_workspace_github import (
    CIResultsManager, GithubException, PRFeedback, PullRequestManager,
)
from mcp_coder.utils.log_utils import OUTPUT
from mcp_coder.workflow_steps.constants import (
    CI_EXPECTED_SHA_MAX_POLL_ATTEMPTS, CI_LOOKUP_FAILED_MAX_POLL_ATTEMPTS,
    CI_POLL_INTERVAL_SECONDS, CODE_SCANNING_MAX_POLL_ATTEMPTS,
)
from mcp_coder.workflow_utils.failure_handling import exception_summary
from mcp_coder.workflow_utils.github_target import Target, manager_kwargs
from mcp_coder.workflow_utils.phase_log import log_phase
from mcp_coder.workflow_utils.rate_limit import as_rate_limit, log_rate_limit_stop

logger = logging.getLogger(__name__)

__all__ = ["AlertGateResult", "run_alert_gate"]
```

`merge_finish.py`:
```python
"""End of an auto-merge: final issue label, failure comment and exit code."""

import logging
from pathlib import Path

from mcp_coder.utils.log_utils import OUTPUT
from mcp_coder.workflow_steps.merge import MergeOutcome
from mcp_coder.workflow_utils.failure_handling import build_failure_comment, post_issue_comment
from mcp_coder.workflow_utils.github_target import Target
from mcp_coder.workflow_utils.label_transitions import apply_final_label

logger = logging.getLogger(__name__)

__all__ = ["finish_auto_merge", "finish_merge_outcome"]
```

`merge.py`:
- Remove `"AlertGateResult"`, `"finish_auto_merge"`, `"finish_merge_outcome"`, `"run_alert_gate"`
  from `__all__`.
- Remove imports now unused: `time`, `PRFeedback`, the whole `workflow_steps.constants` import,
  `build_failure_comment`, `post_issue_comment`, `apply_final_label`.
- Add `from mcp_coder.workflow_steps.merge_alerts import run_alert_gate`.
- Keep `log_phase`, `exception_summary`, `CommentField`, `as_rate_limit`, `log_rate_limit_stop`,
  `CIResultsManager`, `GithubException`, `OUTPUT`, `dataclass`, `field`, `datetime`, `Literal`, `Path`.
- Let `run_ruff_check` (F401) and `run_mypy_check` confirm the import lists.

## HOW — consumers (split the import, no other change)

| File | Change |
|---|---|
| `src/mcp_coder/cli/commands/merge_pr.py` | drop `run_alert_gate` from the `...workflow_steps.merge` import; add `from ...workflow_steps.merge_alerts import run_alert_gate` (relative) |
| `src/mcp_coder/hub/core/actions/merge.py` | `finish_merge_outcome` → `from mcp_coder.workflow_steps.merge_finish import finish_merge_outcome` |
| `src/mcp_coder/workflows/create_pr/post_creation.py` | `finish_auto_merge` → `from mcp_coder.workflow_steps.merge_finish import finish_auto_merge` |
| `src/mcp_coder/workflows/fix_ci/core.py` | same as above |
| `src/mcp_coder/workflows/fix_conflict/core.py` | same as above |

## HOW — tests (patch targets follow the code)

Add `_ALERTS = "mcp_coder.workflow_steps.merge_alerts"` next to the existing module constant in
each file below that needs it. Where both modules are patched, pass the **same** mock object to
the second patch as `new` (items in one `with` are entered in order, so `as` names are usable by
later items).

- `tests/workflow_steps/test_merge_alerts.py`, `mocks` fixture:
  ```python
  patch(f"{_MODULE}.PullRequestManager", return_value=pr_manager) as pr_cls,
  patch(f"{_ALERTS}.PullRequestManager", pr_cls),
  patch(f"{_MODULE}.CIResultsManager") as ci_cls,
  patch(f"{_ALERTS}.CIResultsManager", ci_cls),
  ...
  patch(f"{_ALERTS}.time.sleep") as sleep,   # was f"{_MODULE}.time.sleep"
  ```
  `caplog.at_level(..., logger=_MODULE)` → `logger=_ALERTS` in `test_no_run_logs_warning`,
  `test_open_alert_blocks`, `test_skipped_merges_with_warning`.
- `tests/workflow_steps/test_merge_helpers.py`: import `AlertGateResult, run_alert_gate` from
  `mcp_coder.workflow_steps.merge_alerts`; in the `_gate` fixture the three patches
  (`PullRequestManager`, `CIResultsManager`, `time.sleep`) use `_ALERTS`.
- `tests/workflow_steps/test_merge_reasons.py`: `pr_manager` fixture `time.sleep` → `_ALERTS`.
  `TestCheckAlertGateReasons`: fixture patches `PullRequestManager` and `_wait_for_code_scanning`
  → `_ALERTS`; the `_wait_for_code_scanning` patch in `test_alert_check_failed` → `_ALERTS`.
- `tests/workflow_steps/test_merge_repo_url.py`, `mocks` fixture:
  ```python
  patch(f"{_MODULE}.PullRequestManager", return_value=pr_manager) as pr_manager_cls,
  patch(f"{_ALERTS}.PullRequestManager", pr_manager_cls),
  patch(f"{_ALERTS}.CIResultsManager") as ci_manager_cls,
  patch(f"{_MODULE}._poll_mergeable_state", return_value="blocked") as poll,
  patch(f"{_ALERTS}._wait_for_code_scanning", return_value=None),
  patch(f"{_ALERTS}.time.sleep"),
  patch.multiple(_MODULE, **local_only),
  ```
  `test_alert_check_failed_is_pr_created`: patch → `_ALERTS`. `TestCheckAlertGateRepoUrl`: all
  fixture patches and the patch in `test_failed_scanning_run` → `_ALERTS`.
- `tests/workflow_steps/test_phase_lines_rebase_merge.py`: import `_wait_for_code_scanning` from
  `mcp_coder.workflow_steps.merge_alerts`; in `test_code_scanning_wait_logs_one_pair` patch
  `f"{_ALERTS}.CIResultsManager"` and `f"{_ALERTS}.time.sleep"`. Do not delete this test (only
  guard that `@log_phase` survived). Other `TestMergePhases` tests unchanged.
- `tests/workflow_steps/test_merge_finish.py`: import `finish_auto_merge, finish_merge_outcome`
  from `mcp_coder.workflow_steps.merge_finish` (`MergeOutcome` stays from `merge`);
  `_MOD = "mcp_coder.workflow_steps.merge_finish"`.
- `tests/workflows/fix_ci/test_output_lines.py`, `test_fix_ci_output_line_set`: after the
  existing `_MERGE` patches add `patch(f"{_ALERTS}.PullRequestManager", pr_manager)` and
  `patch(f"{_ALERTS}.CIResultsManager", merge_ci)`.
- `tests/cli/commands/test_gh_tool_merge_pr.py`: `AlertGateResult` imported from
  `mcp_coder.workflow_steps.merge_alerts`.
- `tests/workflow_steps/test_merge.py`: no change.

## HOW — docs (names only, keep the stale line numbers)

- `docs/hub/data-inventory/pr.md`, `finish_auto_merge` row: `merge.py:426-468` → `merge_finish.py:426-468`.
- `docs/hub/data-inventory/repo.md`, `update_issue_labels` row: `finish_auto_merge` (`merge.py:426`) → (`merge_finish.py:426`).
- `docs/repository-setup/github.md`, "Code scanning alerts" row: `auto-merge (`merge.py`)` →
  `auto-merge (`merge_alerts.py`)`. Actions-Read and Contents rows unchanged.

## ALGORITHM (procedure)

```
baseline = targeted pytest passed count
cut AlertVerdict..run_alert_gate blocks -> merge_alerts.py under its header
cut _EXIT_1_LABELS..finish_auto_merge blocks -> merge_finish.py under its header
fix merge.py __all__ / imports; update 5 consumers + 2 test imports
retarget test patches / caplog names; edit 3 doc rows
format, ruff, mypy, pytest (targeted == baseline, then full unit); commit
```

## DATA

No data structure or return value changes. `AlertGateResult`, `MergeOutcome`, `(rc, label_written)`
and `int` exit codes are unchanged.

## Checks

Unit marker filter (use as `markers=[...]`):
`"not git_integration and not claude_cli_integration and not copilot_cli_integration and not install_integration and not jenkins_integration and not langchain_integration and not llm_integration and not mlflow_integration and not setup_integration and not textual_integration and not hub_probe_integration and not hub_ui_integration and not integration"`

1. `run_format_code`
2. `run_ruff_check`, `run_mypy_check`
3. Targeted pytest with the unit filter on: `tests/workflow_steps/test_merge.py`,
   `test_merge_alerts.py`, `test_merge_finish.py`, `test_merge_helpers.py`,
   `test_merge_reasons.py`, `test_merge_repo_url.py`, `test_phase_lines_rebase_merge.py`,
   `tests/workflows/fix_ci/test_output_lines.py`, `tests/cli/commands/test_gh_tool_merge_pr.py`,
   `tests/hub/core/actions/test_merge.py`. Passed count must equal the baseline.
4. `search_files` in `tests/`: no remaining `{_MODULE}.time`, `{_MERGE}.time`,
   `{_MODULE}._wait_for_code_scanning`; every `merge.PullRequestManager` patch in a test that runs
   the real gate has its `_ALERTS` twin.
5. Full unit suite once.
6. Commit (paths only): `refactor(merge): split alert gate and finish step out of merge.py (#1693)`.
