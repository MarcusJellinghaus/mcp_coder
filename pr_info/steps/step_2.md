# Step 2 — implement: plain outcome line instead of `Rebase result: <reason>`

## LLM prompt

> Read `pr_info/steps/summary.md` (design sections 1–2, "Example lines") and this file,
> `pr_info/steps/step_2.md`. Step 1 is done: `rebase_outcome_line` and `WARN_REASONS` exist in
> `src/mcp_coder/workflow_steps/rebase.py`. Implement step 2 only: replace implement's
> `Rebase result: %s` line. Tests first (TDD), then code. Run mypy, ruff and the targeted unit tests
> below, format, commit once.

## WHERE

- `src/mcp_coder/workflows/implement/core.py` — lines after `rebase_outcome = _attempt_rebase_and_push(project_dir)` (today ~170–171)
- `tests/workflows/implement/test_output_lines.py`
- `tests/workflows/implement/test_core_workflow.py` (`test_rebase_outcome_reason_logged_and_workflow_continues`)

## WHAT / HOW

Extend the import: `from mcp_coder.workflow_steps.rebase import WARN_REASONS, _attempt_rebase_and_push, rebase_outcome_line`.
No new function; inline at the call site. `_attempt_rebase_and_push` is still called with `project_dir`
only (no `start_level` / `start_message`). implement has no branch in scope → pass `None`.

## ALGORITHM

```
outcome = _attempt_rebase_and_push(project_dir)
if not outcome.ok:
    level = logging.WARNING if outcome.reason in WARN_REASONS else OUTPUT
    # implement does not reset after a failed push: the local branch stays rebased, unpushed
    tail = "continuing" if outcome.reason == "push_failed" else "continuing without rebase"
    logger.log(level, "%s; %s", rebase_outcome_line(outcome, None, "Before implementing: "), tail)
```

## DATA

No return value changes. Example lines:
- conflict (files a.py, b.py, `branch_unchanged=True`), OUTPUT:
  `Before implementing: rebase stopped on conflicts (likely in 2 file(s): a.py, b.py) - aborted, branch unchanged; continuing without rebase`
- dirty_tree, WARNING: `Before implementing: uncommitted changes in the working tree; continuing without rebase`
- push_failed, WARNING: `Before implementing: push failed - check origin/<branch> before re-running; continuing`

## Tests (write first)

- `tests/workflows/implement/test_output_lines.py`:
  - in the full-run test (~line 596) remove `"Rebase result: ok"` from the expected list (no line for `ok`).
  - new test, modelled on the existing one that patches `f"{_CORE}._attempt_rebase_and_push"` (~line 338):
    a `RebaseOutcome("conflict", "main", "abc1234", ("a.py", "b.py"), branch_unchanged=True)` logs exactly
    the conflict line above at OUTPUT; no record at WARNING or above from a `mcp_coder` logger; the line
    does not match `SECTION_PATTERN`.
- `tests/workflows/implement/test_core_workflow.py:440`: replace `"Rebase result: dirty_tree"` with an
  assertion that a WARNING record reads
  `"Before implementing: uncommitted changes in the working tree; continuing without rebase"`.
- Optional parametrized case: `push_failed` → WARNING with tail `; continuing`; `no_base` → OUTPUT.

## Checks

Unit filter from the summary; test paths `tests/workflows/implement/test_output_lines.py`,
`tests/workflows/implement/test_core_workflow.py`. Then mypy, ruff, format, commit.
