# Step 1 — Check-problem signal through the rebase engine

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_1.md`) only.
Write the tests first, then the code. Keep stop texts, `PLAIN_REASONS` and `comment_reason`
unchanged. One commit.

## WHERE

- `src/mcp_coder/workflow_steps/rebase/git_only.py`
- `src/mcp_coder/workflow_steps/rebase/check_loop.py`
- `src/mcp_coder/workflow_steps/rebase/engine.py`
- `src/mcp_coder/workflow_steps/rebase/fallback.py`

## WHAT

- `git_only.py`:
  - `CheckProblem = Literal["could_not_run", "still_failing"]` next to `RebaseReason`.
  - `RebaseOutcome.check_problem: CheckProblem | None = None` (last field; document it in the
    class docstring: set by the LLM rebase when it stopped because the checks could not run or
    still fail; the branch was reset).
- `check_loop.py`:
  - `LoopResult.check_problem: CheckProblem | None = None` (last field, docstring entry).
  - `_baseline` no longer catches `CheckRunError`; its docstring says a `CheckRunError` propagates
    with the branch at `pre_sha`.
  - `verify_and_fix` wraps the `_baseline(...)` call:
    `except CheckRunError as exc: return LoopResult(f"Baseline checks failed to run: {exc}", len(seen), seconds, "could_not_run")`.
  - The "N unfixed regression(s)" return passes `check_problem="still_failing"`.
  - Update the module docstring line about `CheckRunError` if needed (the stop text list stays).
- `engine.py`:
  - `_end(run, reason, text, *, needs_human=False, push_rejected=False, stats=None, check_problem: CheckProblem | None = None)`
    → passes `check_problem` into `RebaseOutcome`.
  - `_verify`: `_end(..., needs_human=True, check_problem=result.check_problem)`.
  - `run_llm_rebase`'s `except CheckRunError` branch: `_end(..., needs_human=True, check_problem="could_not_run")`.
- `fallback.py`: `if not result.ok: return replace(outcome, llm_detail=result.llm_detail, check_problem=result.check_problem)`.

## HOW

`CheckProblem` is imported from `.git_only` in `check_loop.py` and `engine.py` (both already import
from it). No export from the package `__init__` is needed.

## ALGORITHM (verify_and_fix, changed part)

```
if keys and state.baseline is None:
    try: baseline = _baseline(...)
    except CheckRunError as exc:
        return LoopResult(f"Baseline checks failed to run: {exc}", len(seen), seconds, "could_not_run")
    if isinstance(baseline, str): return LoopResult(baseline, len(seen), seconds)
...
return LoopResult(f"{n} unfixed regression(s)", len(seen), seconds, "still_failing")
```

## DATA

- `LoopResult(stop, regressions_found, checks_seconds, check_problem)`.
- `RebaseOutcome.check_problem`: `"could_not_run"` (baseline failed to run, verification run
  failed to run, toolkit config failed to load), `"still_failing"` (unfixed regressions), else
  `None`.

## TESTS

- `tests/workflow_steps/rebase/test_check_loop.py`:
  - baseline `CheckRunError` → same stop text as before, `check_problem == "could_not_run"`, branch
    left at `pre_sha` (no reset forward);
  - unfixed regression / stall → `check_problem == "still_failing"`;
  - clean run and the other baseline stops → `check_problem is None`;
  - update existing equality asserts on `LoopResult` for the new field.
- `tests/workflow_steps/rebase/test_engine.py`, `test_engine_regression.py`:
  - verification `CheckRunError` and toolkit load failure → `"could_not_run"`;
  - baseline failure → `"could_not_run"`; unfixed regressions → `"still_failing"`;
  - success and non-check failures → `None`.
- `tests/workflow_steps/rebase/test_fallback.py`: a failed LLM result with `check_problem` set →
  the returned outcome keeps the git-only `reason` and carries `check_problem`.
- Integration tests touching this step: `git_integration` tests in `test_fallback.py` and
  `test_engine_branch_moved.py` (local git only).
