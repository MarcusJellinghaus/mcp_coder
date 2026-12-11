# Step 5 — `_attempt_rebase_and_push`: configurable start line + `branch_unchanged`

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_5.md`. Implement step 5 only, test
> first, in `src/mcp_coder/workflow_steps/rebase.py`: keyword-only `start_level` /
> `start_message` on `_attempt_rebase_and_push` (defaults = today's INFO line), and the
> `RebaseOutcome.branch_unchanged` field set only when verified after a failed git-only rebase.
> Extend `tests/workflow_steps/test_rebase.py`. Run mypy, ruff and the unit tests of
> `tests/workflow_steps/`. One commit:
> `feat(rebase): configurable git-only start line and verified abort flag`.

## WHERE

- `src/mcp_coder/workflow_steps/rebase.py`
- `tests/workflow_steps/test_rebase.py`

## WHAT

```python
@dataclass(frozen=True)
class RebaseOutcome:
    reason: RebaseReason
    base_branch: str | None = None
    base_sha: str | None = None
    files: tuple[str, ...] = ()
    llm_detail: str | None = None
    branch_unchanged: bool = False  # verified: no rebase in progress, HEAD == pre-rebase SHA

@log_phase("rebase")
def _attempt_rebase_and_push(
    project_dir: Path,
    *,
    start_level: int = logging.INFO,
    start_message: str = "Rebasing onto origin/%s...",
) -> RebaseOutcome

def _branch_unchanged(project_dir: Path, pre_sha: str) -> bool  # never raises
```

## HOW

- Import `is_rebase_in_progress` from `mcp_coder.mcp_workspace_git` (already exported; used by
  `workflows/rebase.py`).
- Replace `logger.info("Rebasing onto origin/%s...", target)` with
  `logger.log(start_level, start_message, target)`.
- Document both new arguments and the new attribute in the docstrings.
- Callers (implement, create_pr, merge) are not touched.

## ALGORITHM

```
def _branch_unchanged(project_dir, pre_sha):
    try: return not is_rebase_in_progress(project_dir) and get_latest_commit_sha(project_dir) == pre_sha
    except Exception: return False
# in _attempt_rebase_and_push, failed-rebase branch:
reason, files = _classify_failed_rebase(project_dir, target)
return RebaseOutcome(reason, target, sha, files, branch_unchanged=_branch_unchanged(project_dir, pre_sha))
```

## DATA

`branch_unchanged` is `True` only on `conflict` / `rebase_failed` outcomes whose clean abort was
verified; `False` everywhere else.

## Tests (write first)

- Add an autouse fixture patching `f"{_MODULE}.is_rebase_in_progress"` with `return_value=True`
  so existing equality assertions on failed-rebase outcomes keep `branch_unchanged=False`.
- Failed rebase, `is_rebase_in_progress` False and HEAD unchanged (the `get_latest_commit_sha`
  mock returns the same SHA) → `outcome.branch_unchanged is True`.
- Rebase still in progress → `False`; HEAD differs (side_effect of two SHAs) → `False`;
  `is_rebase_in_progress` raises → `False`.
- Default start line: an INFO record `Rebasing onto origin/main...`.
- `start_level=OUTPUT, start_message="Rebase 1/2: git-only rebase onto origin/%s"` → an OUTPUT
  record `Rebase 1/2: git-only rebase onto origin/main`.
