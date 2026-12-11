# Step 8 — review: `Rebase gate did not pass (…)` shows `_REBASE_HANDOFF`'s reason text

## LLM prompt

> Read `pr_info/steps/summary.md` (design section 4) and this file, `pr_info/steps/step_8.md`.
> Steps 1–7 are done. Implement step 8 only: review's WARNING in `_after_steps`
> (`src/mcp_coder/workflows/review/steps.py`) shows the reason text of `_REBASE_HANDOFF[reason]`
> (`src/mcp_coder/workflows/review/handoff.py`, unchanged) instead of the raw reason. Tests first (TDD),
> then code. Run mypy, ruff and the targeted unit tests below, format, commit once. Then run the full
> unit suite once (see summary, Checks) and fix any failure.

## WHERE

- `src/mcp_coder/workflows/review/steps.py` — `_after_steps`, the `logger.warning("Rebase gate did not pass (%s); …")` call
- `tests/workflows/review/test_steps.py` — `test_failed_rebase_gate_returns_outcome_and_warns`

## WHAT / HOW

`from .handoff import _REBASE_HANDOFF` (no cycle: `handoff` imports only `.config` and `.verdict` from
the package). Do not change `_REBASE_HANDOFF`.

## ALGORITHM

```
if not outcome.ok:
    entry = _REBASE_HANDOFF.get(outcome.reason)
    reason_text = entry[1] if entry else outcome.reason
    logger.warning("Rebase gate did not pass (%s); routing to needs-human", reason_text)
    phase.fail(); return "rebase", outcome, None
```

## DATA

Example: `dirty_tree` →
`Rebase gate did not pass (Rebase not attempted: the working tree has staged or modified tracked files); routing to needs-human`.
Return value unchanged.

## Tests (write first) — `tests/workflows/review/test_steps.py`

- `test_failed_rebase_gate_returns_outcome_and_warns`: replace `"dirty_tree" in message` with an exact
  check: a WARNING equals
  `f"Rebase gate did not pass ({_REBASE_HANDOFF['dirty_tree'][1]}); routing to needs-human"`, and no
  WARNING contains the raw `dirty_tree`.
- Optional: parametrize over all keys of `_REBASE_HANDOFF`.

## Checks

Unit filter from the summary; test path `tests/workflows/review`. Then mypy, ruff. Then the full unit
suite once (unit filter, no paths); on failure fix and re-run only the failed tests. Format, commit.
