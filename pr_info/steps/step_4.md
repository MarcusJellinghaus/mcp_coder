# Step 4 — `LlmRebaseStats`, check time, `Conflicts resolved` line

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_4.md`. Implement step 4 only, test
> first: add the frozen dataclass `LlmRebaseStats` to `src/mcp_coder/workflow_steps/rebase.py`,
> add `stats: LlmRebaseStats | None = None` to `RebaseRunResult`, and make `run_rebase_workflow`
> collect the stats (files resolved by the LLM, regressions fixed, summed check time) and log
> `Conflicts resolved (<duration>)` after the conflict loop when an LLM stop ran. Extend
> `tests/workflows/rebase/test_workflow.py` / `test_workflow_regression.py`. Run mypy, ruff and the
> unit tests of `tests/workflows/rebase/` and `tests/workflow_steps/test_rebase.py`.
> One commit: `feat(rebase): collect LLM rebase stats and conflict-loop duration`.

## WHERE

- `src/mcp_coder/workflow_steps/rebase.py` — new `LlmRebaseStats`
- `src/mcp_coder/workflows/rebase.py` — `RebaseRunResult.stats`, `_end(..., stats=None)`,
  collection in `run_rebase_workflow`
- `tests/workflows/rebase/test_workflow.py`, `test_workflow_regression.py`

## WHAT

```python
# workflow_steps/rebase.py
@dataclass(frozen=True)
class LlmRebaseStats:
    """Facts of a successful LLM rebase, for end lines."""
    files_resolved: int      # distinct non-pr_info/ files the LLM resolved, across all stops
    regressions_fixed: int   # regressions of the first verify run that the fix loop cleared
    checks_seconds: float    # wall time of all check runs (baseline, verify, re-checks)

# workflows/rebase.py
@dataclass(frozen=True)
class RebaseRunResult:
    exit_code: int
    reason: str
    push_rejected: bool = False
    branch_check: BranchCheck | None = None
    stats: LlmRebaseStats | None = None  # set only on the force-push success exit

def _end(exit_code, reason, *, automated=False, push_rejected=False,
         branch_check=None, stats: LlmRebaseStats | None = None) -> RebaseRunResult
```

## HOW

- `import time`; import `format_elapsed_time` from `mcp_coder.workflow_utils.failure_handling`;
  import `LlmRebaseStats` from `mcp_coder.workflow_steps.rebase` (existing import block).
- Local helper inside `run_rebase_workflow` replacing the three direct `_run_all_checks(...)`
  calls (keeps `_run_all_checks` and its test mocks unchanged):

```python
checks_seconds = 0.0

def run_checks() -> tuple[set[FailureKey], FixTexts]:
    nonlocal checks_seconds
    started = time.monotonic()
    try:
        return _run_all_checks(project_dir, automated)
    finally:
        checks_seconds += time.monotonic() - started
```

  (import `FailureKey`, `FixTexts` from `rebase_checks` for the annotation.)

## ALGORITHM

```
resolved: set[str] = set(); loop_started = time.monotonic()   # just before rebase_start
in the loop, after `others` passed the marker checks: resolved.update(others)
after the loop: if stop: logger.log(OUTPUT, "Conflicts resolved (%s)",
                                    format_elapsed_time(time.monotonic() - loop_started))
after the first verify run: regressions_found = len(regressions)
push success: return end(0, f"Force-pushed ...", stats=LlmRebaseStats(
                  len(resolved), regressions_found, checks_seconds))
```

`regressions_found` is the "fixed" count because the push is reached only when no regression is left.

## DATA

`RebaseRunResult.stats` is `None` on every exit except the force-push success.

## Tests (write first)

- Success with two conflict stops resolving `a.py` then `a.py, b.py` →
  `result.stats.files_resolved == 2`; `pr_info/` files never counted.
- Success with no regression → `regressions_fixed == 0`; success after the fix loop cleared one
  regression (`_REGRESSION`) → `regressions_fixed == 1`.
- `checks_seconds >= 0` and `stats is not None` on success; `stats is None` on an abort exit and on
  the "nothing to do" exit.
- OUTPUT contains a line matching `^Conflicts resolved \(\d+s\)$` after an LLM stop; no such line
  when the rebase completed without a stop.
- Update the equality assertion in `test_workflow_regression.py` (`RebaseRunResult(0, ...)`) to
  compare `exit_code` / `reason` (stats now present).
