# Step 3 — `blocked` / `unstable` whatever the CI state; CI tooltip describes the aggregate

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_3.md`.
> Write the tests first, then the code. Keep the change to what this step
> lists. One commit for the step.

## WHERE

- `src/mcp_coder/workflows/pr_health/assess.py` (`PrHealth.ci_run_count`, `_check_ci`)
- `src/mcp_coder/hub/core/assess/pr_cell.py` (`_state_flags`, CI flag sources)
- Tests: `tests/hub/core/assess/test_pr_cell.py`,
  `tests/hub/core/assess/test_pr_cell_order.py`, the `_check_ci` tests under
  `tests/workflows/pr_health/` (e.g. `test_assess_full_mode.py`),
  plus any test asserting the old `"latest CI run…"` sources
  (`test_pr_cell_memory.py`, `test_pr_rows.py`, `columns/test_pr.py`)

## WHAT

```python
# PrHealth
ci_run_count: int | None = None
"""Number of CI runs the aggregate CI verdict covers; None = not checked or unknown."""

# pr_cell.py
def _ci_runs(health: PrHealth) -> str:
    """Return "N CI run(s) on the head", or "CI runs on the head" without a count."""
```

## HOW

- `_check_ci`: `ci_run_count=len(run.get("run_ids") or []) or None`.
- CI flag sources:
  - `CI failing`: `f"{_ci_runs(health)}: {health.ci_conclusion}"`
  - `CI running`: `f"{_ci_runs(health)}: not all completed"`
  - `CI passed`: `f"{_ci_runs(health)}: success"`
  The `CI run:` tooltip line (`ci_run_url`, newest run) is unchanged.
- `_state_flags`: drop the `ci_busy` condition; `blocked` / `unstable` show on
  any non-draft PR. Update its docstring and the module/`PrHealth` docstrings
  that say "latest CI run" for the verdict (`ci_run_url` stays "newest run").

## ALGORITHM

```
def _ci_runs(health):
    n = health.ci_run_count
    if not n: return "CI runs on the head"
    return f"{n} CI run{'' if n == 1 else 's'} on the head"
```

## DATA

- Tooltip line example: `CI failing: 3 CI runs on the head: failure`.

## Tests (write first)

- `test_blocked_and_unstable_hidden_while_ci_busy` → becomes "shown while CI
  is running / failing" (`blocked` and `unstable` present).
- Draft still hides `behind base` / `blocked` / `unstable`.
- CI sources with `ci_run_count` 1, 3 and `None`.
- `_check_ci` sets `ci_run_count` from `run_ids`; missing `run_ids` → `None`.
