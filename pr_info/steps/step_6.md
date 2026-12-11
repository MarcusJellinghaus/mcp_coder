# Step 6 — `rebase_with_llm_fallback`: `Rebase 1/2`, stop line, `Rebase 2/2`, stats on the outcome

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_6.md`. Implement step 6 only, test
> first: `rebase_with_llm_fallback` (`src/mcp_coder/workflows/rebase_automated.py`) passes the
> `Rebase 1/2` start line to `_attempt_rebase_and_push`, replaces the "ended with …" line by the
> git-only stop line plus `Rebase 2/2: LLM rebase onto origin/<base>`, and copies
> `RebaseRunResult.stats` into the new `RebaseOutcome.llm_stats` on LLM success. Adapt
> `tests/workflows/rebase/test_rebase_automated.py` and `tests/workflow_steps/test_rebase.py`
> (new field). Run mypy, ruff and the unit tests of the changed modules (plus
> `tests/workflow_utils/test_phase_lines_shared.py`). One commit:
> `feat(rebase): numbered rebase stages and git-only stop line`.

## WHERE

- `src/mcp_coder/workflow_steps/rebase.py` — `RebaseOutcome.llm_stats`
- `src/mcp_coder/workflows/rebase_automated.py`
- `tests/workflows/rebase/test_rebase_automated.py`

## WHAT

```python
# workflow_steps/rebase.py — RebaseOutcome gets (after branch_unchanged):
llm_stats: LlmRebaseStats | None = None  # set only when the LLM rebase succeeded

# rebase_automated.py
def _stop_line(outcome: RebaseOutcome) -> str
```

## HOW

- `outcome = _attempt_rebase_and_push(project_dir, start_level=OUTPUT,
  start_message="Rebase 1/2: git-only rebase onto origin/%s")`.
- `logger.log(OUTPUT, "%s", _stop_line(outcome))` right after the trigger-reason check, **before**
  the `.mcp-coder/` guard (so the stop is visible even when the LLM rebase is skipped).
- Inside `with log_phase("rebase_llm")`: replace the "Git-only rebase ended with %s - trying the LLM
  rebase" line by `logger.log(OUTPUT, "Rebase 2/2: LLM rebase onto origin/%s", outcome.base_branch)`.
- Final success return:
  `replace(outcome, reason="ok", files=(), llm_detail=result.reason, llm_stats=result.stats or LlmRebaseStats(0, 0, 0.0))`.
  `llm_stats` is therefore always set when the LLM path reaches `ok`, also when
  `run_rebase_workflow` exits 0 without a push and with `stats=None` (`Already current with
  origin/<base>; nothing to do`). Import `LlmRebaseStats` from `mcp_coder.workflow_steps.rebase`.
- Docstring of `RebaseOutcome`: document `llm_stats` (non-None exactly when the LLM rebase
  path ended `ok`).

## ALGORITHM (`_stop_line`)

```
if outcome.reason == "conflict":
    text = "Git-only rebase stopped on conflicts"
    if outcome.files: text += f" (likely in {len(outcome.files)} file(s): {', '.join(outcome.files)})"
else: text = "Git-only rebase failed"
if outcome.branch_unchanged: text += " - aborted, branch unchanged"
return text
```

## DATA

`RebaseOutcome.llm_stats` is `None` for git-only outcomes and for every LLM failure path, and
never `None` on an `ok` outcome reached through the LLM rebase.

## Tests (write first)

In `test_rebase_automated.py` (the `mocks` fixture patches `_attempt_rebase_and_push`):
- `test_llm_fallback_line_at_output` → OUTPUT lines equal
  `["Git-only rebase stopped on conflicts (likely in 2 file(s): a.py, b.py)",
    "Rebase 2/2: LLM rebase onto origin/main"]` (the mocked `_attempt_rebase_and_push` logs nothing).
- `branch_unchanged=True` → stop line ends with ` - aborted, branch unchanged`.
- `rebase_failed` → `Git-only rebase failed`.
- `_attempt_rebase_and_push` called with `start_level=OUTPUT` and
  `start_message="Rebase 1/2: git-only rebase onto origin/%s"`.
- `.mcp-coder/` guard problem → stop line logged, no `Rebase 2/2` line.
- LLM success with `RebaseRunResult(0, "...", stats=LlmRebaseStats(2, 0, 5.0))` →
  `result.llm_stats == LlmRebaseStats(2, 0, 5.0)`; LLM failure → `llm_stats is None`.
- LLM path exits 0 without a push and with `stats=None`
  (`RebaseRunResult(0, "Already current with origin/main; nothing to do")`) →
  `result.reason == "ok"` and `result.llm_stats == LlmRebaseStats(0, 0, 0.0)` (not None).
- Non-trigger outcomes: unchanged (`is outcome`), no stop line.
