<!--
title: Hub: GitHub rate-limit budget in the footer, polls stretch when low
repo: MarcusJellinghaus/mcp_coder
labels: [enhancement, github]
step: F14
depends_on: [H1a, MW3]
blocks: []
-->

**Blocked by** {{H1a}}, {{MW3}}. Part of epic {{EPIC}} (step F14).

## Purpose

The hub, `mcp-coder coordinator`, vscodeclaude and Jenkins jobs share one GitHub token. Today the only signal is the rate-limit error itself, after which all GitHub work stops. After this issue the footer shows the remaining budget and its reset time, and the hub polls GitHub less often as the budget runs low, so it does not hit the limit with all repos shown.

## Scope

- **Shim**: export MW3's `get_rate_limit_status()` (and its return type) from `mcp_coder.mcp_workspace_github`; no other module imports `mcp_workspace`.
- **Source** `hub/core/sources/rate_limit.py` (H1a `FactSource`, `cost="local"`, 15 s): reads `get_rate_limit_status()` — the values kept from the last REST and GraphQL responses, no network call — into `SourceResult.global_facts` under the footer part `RATE_LIMIT: PartKey[Mapping[str, RateLimitStatus]]` (declared in this module, [data-model.md](../data-model.md) §3), with the time they were recorded.
- **Policy** `hub/core/rate_budget.py` (pure, table-tested): `stretch_factor(status, now) -> float | None`; `None` = pause GitHub polls until reset. Start with tiers on the lower of REST and GraphQL remaining / limit: > 50 % → 1×, 20–50 % → 2×, 5–20 % → 4×, < 5 % → pause until `reset_at`. `BudgetIntervalPolicy` implements H1a's `IntervalPolicy`: `github` sources get `interval × factor`, `local` sources are untouched (Jenkins keeps its fast poll, N-02). User actions (refresh one issue, merge) are never blocked; they are logged when they run on a low budget.
- Registered as the engine's interval policy in place of H1a's default (one line); H1a's pause on `GitHubRateLimitError` stays as the last resort.
- **Footer segment** `hub/core/footer/rate_limit.py` (H1a footer registry): `GitHub 3 120/5 000 · resets 14:32`, attention yellow at 2×, red when paused; tooltip with REST and GraphQL separately, the age of the values, and the current stretch ("polls every 6 min instead of 3").
- One INFO log line when the factor changes.

## Requirements covered

- R-109 — budget in the footer; poll intervals stretch when it runs low.
- N-02 — GitHub calls stay within the rate limit; Jenkins carries the fast polling.

## Out of scope

Tracking the budget in mcp-workspace (MW3); changing CLI behaviour on a rate limit; per-repo budgets.

## Acceptance criteria

- [ ] The footer shows remaining / limit and reset time once any GitHub call has been made, and "unknown" before.
- [ ] With a fake status at 30 %, 10 % and 2 %, GitHub sources poll at 2×, 4× and pause until reset; local sources are unchanged.
- [ ] After the reset time the normal interval returns without restart.
- [ ] Manual refresh still runs when paused, and logs that the budget is low.
- [ ] Unit tests for `stretch_factor` and `BudgetIntervalPolicy` without a display.

## Decisions

- Applied: D-08 (intervals in code), D-17 (REST).
- To settle in analysis: tier thresholds (or a reset-time-aware budget: remaining calls / minutes to reset vs. the hub's measured call rate); whether manual refresh is refused below a hard floor.

## Dependencies / references

- Read first: docs/hub/requirements.md (R-109, N-02), docs/hub/architecture.md (§4 pollers, §10 risks), docs/hub/mcp-workspace-improvements.md (W-4).
- Code: `workflow_utils/rate_limit.py` (`as_rate_limit`, `log_rate_limit_stop`), `GitHubRateLimitError.reset_at`.
- Epic {{EPIC}}; depends on {{H1a}}, {{MW3}} (merged in mcp-workspace; siblings install from GitHub HEAD, so no version bump in `pyproject.toml`).
