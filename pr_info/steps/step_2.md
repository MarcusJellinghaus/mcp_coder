# Step 2 — Move the pure budget rules to `workflow_utils/rate_budget.py`

## LLM prompt

> Read `pr_info/steps/summary.md` (Part 2, "Shared pure rules move down a layer") and this file. Implement step 2 only: a pure move, no behaviour change. Move the tests with the code. One commit.

## WHERE

- New: `src/mcp_coder/workflow_utils/rate_budget.py`
- `src/mcp_coder/hub/core/rate_budget.py` (rules removed, module docstring updated)
- `src/mcp_coder/hub/core/footer/rate_limit.py`, `src/mcp_coder/hub/core/sources/rate_limit.py` (imports)
- New: `tests/workflow_utils/test_rate_budget.py`
- `tests/hub/core/test_rate_budget.py` (moved tests removed, imports)
- `docs/hub/data-inventory/snapshot-footer.md` (`stretch_factor` row: new module path). Grep `docs/` for `hub/core/rate_budget` and fix other mentions of the moved names.

## WHAT

Moved unchanged (`move_symbol` from `hub/core/rate_budget.py`):

```python
COUNTED_RESOURCES: tuple[str, ...] = ("core", "graphql")
def _ratio(status: RateLimitStatus, now: datetime) -> Fraction: ...
def lowest_ratio(status: Mapping[str, RateLimitStatus] | None, now: datetime) -> tuple[str, RateLimitStatus] | None: ...
def stretch_factor(status: Mapping[str, RateLimitStatus] | None, now: datetime) -> float | None: ...
```

Staying in the hub: `RATE_LIMIT`, `utc_now`, `snapshot_status`, `BudgetIntervalPolicy` (which now imports `stretch_factor` from `mcp_coder.workflow_utils.rate_budget`).

## HOW

- `workflow_utils/rate_budget.py` imports only the stdlib and `mcp_coder.mcp_workspace_github.RateLimitStatus`. Module docstring: pure budget rules shared by the hub's interval policy / footer and the CLI coordinator; no I/O.
- Callers import from `mcp_coder.workflow_utils.rate_budget`; `hub/core/rate_budget.py` does **not** re-export.
- `hub/core/rate_budget.py` docstring: the `RATE_LIMIT` fact and the interval policy; the tiers live in `workflow_utils.rate_budget`.

## ALGORITHM

none (move only).

## DATA

unchanged.

## TESTS

- Move `test_stretch_factor_tiers`, `test_expired_record_counts_as_full_budget`, `test_unknown_budget_keeps_interval`, `test_unknown_resource_is_ignored`, `test_lowest_ratio_decides` and `test_expired_resource_counts_as_full` to `tests/workflow_utils/test_rate_budget.py`. Give that file its own `NOW` constant (a fixed UTC-aware datetime): `tests.workflow_utils` must not import `tests.hub` (import-linter test independence).
- `tests/hub/core/test_rate_budget.py` keeps the snapshot and policy tests.
- Run the hub footer / source / policy tests to confirm the imports.

Slow / integration tests: none.
