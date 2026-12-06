# Summary — #1578 Hub: GitHub rate-limit budget in the footer, polls stretch when low

Part of epic #1561 (step F14). Blockers merged: H1a (#1569, PR #1605) and MW3
(mcp-workspace #452, PR #454).

## Goal

The hub shows the remaining GitHub budget (`core` / `graphql`) and its reset time
in the footer. `github`-cost sources and cycles poll less often as the budget runs
low: `< 50 %` → 2×, `< 20 %` → 4×, `< 5 %` → paused until `reset_at`. `local`
items (Jenkins, sessions, the rate-limit source itself) keep their interval.

## Architectural / design changes

- **New fact, no new network call.** MW3 keeps the `x-ratelimit-*` values of the
  last GitHub responses in process memory (`get_rate_limit_status()`). A new
  `local` fact source (`rate_limit`, 15 s) copies that record into the global fact
  `RATE_LIMIT`. `Fact.fetched_at` is the poll time, so the fact never looks stale
  between polls; the age of the values comes from `observed_at` inside the value.
- **Pure budget module `hub/core/rate_budget.py`.** Holds `RATE_LIMIT`,
  `COUNTED_RESOURCES`, `utc_now`, `lowest_ratio`, `stretch_factor`,
  `BudgetIntervalPolicy`. No I/O. Policy, source and footer share it, so the
  footer text and colour always match what the scheduler does.
  - `lowest_ratio(status, now)` picks the resource with the lowest
    `remaining / limit` (exact `Fraction`), ignoring `limit <= 0`; a record with
    `reset_at <= now` counts as a full budget (ratio 1). Without the expiry rule
    the pause would never end, because no GitHub poll runs during the pause.
  - `stretch_factor` applies fixed integer tiers (`remaining * 20 < limit` etc.).
- **Interval policy swap.** `build_engine` passes `BudgetIntervalPolicy()` instead
  of `DefaultIntervalPolicy()`. H1a's scheduler already calls the policy only for
  `cost == "github"` items on every tick, skips paused `after`-followers, and lets
  `engine.refresh()` bypass the policy — so the engine is **not** changed. The
  pause ends on the first tick after `reset_at`.
- **Allowlist in one place.** The source keeps only `core` and `graphql`; the
  policy and footer use whatever the fact holds.
- **Import-cycle guard.** `rate_budget.py` imports `FactSource` / `Cycle` only
  under `TYPE_CHECKING` (`sources/__init__` imports `sources/rate_limit.py`, which
  imports `rate_budget`).
- **Footer segment** `rate_limit` (order 30): `GitHub 3 120/5 000 · resets 14:32`,
  `GitHub unknown`, or `GitHub budget low — polls paused until 14:32`; yellow at
  4×, red when paused; tooltip lists `core`, `graphql` (with age) and the stretch
  ("polls every 6 min instead of 3", M = `IssueCacheSource.interval`).
- H1a's error pause (`GitHubRateLimitError` → `ENGINE_STATE`) stays unchanged as
  the last resort.

## Files

Created:

| File | Purpose |
|---|---|
| `src/mcp_coder/hub/core/rate_budget.py` | `RATE_LIMIT`, `COUNTED_RESOURCES`, `utc_now`, `lowest_ratio`, `stretch_factor`, `snapshot_status`, `BudgetIntervalPolicy` |
| `src/mcp_coder/hub/core/sources/rate_limit.py` | `RateLimitSource` |
| `src/mcp_coder/hub/core/footer/rate_limit.py` | `render_rate_limit`, `RATE_LIMIT_SEGMENT` |
| `tests/hub/core/test_rate_budget.py` | table tests of tiers, policy, `current_intervals` |
| `tests/hub/core/sources/test_rate_limit.py` | source tests |
| `tests/hub/core/footer/test_rate_limit.py` | footer tests |

Modified:

| File | Change |
|---|---|
| `src/mcp_coder/mcp_workspace_github.py` | export `RateLimitStatus`, `get_rate_limit_status` |
| `src/mcp_coder/hub/core/app.py` | `BudgetIntervalPolicy()` replaces `DefaultIntervalPolicy()` |
| `src/mcp_coder/hub/core/sources/__init__.py` | add `RateLimitSource()` to `SOURCES` |
| `src/mcp_coder/hub/core/footer/__init__.py` | add `RATE_LIMIT_SEGMENT` to `SEGMENTS` |
| `tests/test_mcp_workspace_github_exports.py` | export test |
| `tests/hub/core/test_app.py` | `SOURCES` registry list |
| `tests/hub/core/footer/test_basic.py` | `SEGMENTS` registry list |
| `tests/hub/core/test_engine_policy.py` | engine tests with `BudgetIntervalPolicy` |
| `docs/hub/data-inventory/hub-memory-and-settings.md` | F1 interval 2 min → 3 min |
| `docs/hub/data-inventory/snapshot-footer.md` | stretch factor computed in the policy; drop optional `GET /rate_limit` |
| `docs/hub/data-model.md` | `RATE_LIMIT` declared in `hub/core/rate_budget.py` |

No changes to `engine.py`, `scheduler.py`, `pyproject.toml`, `.importlinter` or
`tach.toml`.

## Steps

1. Shim export of `get_rate_limit_status` / `RateLimitStatus`.
2. `hub/core/rate_budget.py` (pure policy) + table tests.
3. `hub/core/sources/rate_limit.py` + tests.
4. `hub/core/footer/rate_limit.py` + tests.
5. Registration (`app.py`, `SOURCES`, `SEGMENTS`) + registry tests + engine tests.
6. Docs.

## Checks per step

Run `mcp__mcp-tools-py__run_format_code`, then pylint, pytest (fast unit set with
`-n auto`, see CLAUDE.md), mypy; also `run_lint_imports_check` for steps 1–5.
All must pass. Each step is exactly one commit.
