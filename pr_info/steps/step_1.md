# Step 1 — Move the pure scheduling rules out of `sources/pr_health.py`

Pure refactor, no behaviour change. `sources/pr_health.py` is at 731 of 750
lines; later steps add about 30 lines. See `pr_info/steps/summary.md`
("File size").

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_1.md`).
> Implement only this step: move `is_final`, `_next_due` and the constants
> they use from `src/mcp_coder/hub/core/sources/pr_health.py` into a new
> module `src/mcp_coder/hub/core/sources/pr_health_rules.py`, keeping every
> public name importable from `pr_health`. No behaviour change. Use the
> refactoring tools (`move_symbol`) where they fit. Run the project's checks
> for the changed modules and commit once.

## WHERE

- New: `src/mcp_coder/hub/core/sources/pr_health_rules.py`
- Changed: `src/mcp_coder/hub/core/sources/pr_health.py`

## WHAT

Move unchanged (code and docstrings):

- constants `RECHECK`, `GRACE`, `UNKNOWN_RECHECK`, `UNKNOWN_RETRIES`
- `def is_final(health: PrHealth) -> bool`
- `def _next_due(health: PrHealth, now: datetime, streak: int) -> tuple[datetime | None, int]`

`pr_health_rules.py` gets a one-line module docstring
("Pure scheduling rules of the ``pr_health`` source: finality and next due time.")
and imports only `datetime`, `timedelta` and `PrHealth`.

## HOW

- `pr_health.py` imports the moved names from `.pr_health_rules` and keeps
  `RECHECK`, `GRACE`, `UNKNOWN_RECHECK`, `UNKNOWN_RETRIES`, `is_final` in
  its `__all__` (re-export), so existing imports
  (`from ...sources.pr_health import RECHECK, is_final`, tests included) keep
  working.
- If `move_symbol` rewrote test imports to `pr_health_rules`, that is fine;
  either import path must work.
- `pr_health_rules.py` must not import `pr_health` (no cycle).

## ALGORITHM

None (move only).

## DATA

Unchanged.

## Tests

No new tests. The existing `tests/hub/core/sources/test_pr_health*.py`
tests must pass unchanged (apart from import paths a move tool rewrites).
