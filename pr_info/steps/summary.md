# Summary — #1744 feat(pr_health): branch CI through the PR cache for issues without a PR

Part of #1719. Blocker MarcusJellinghaus/mcp-workspace#479 is merged (PR #484):
`PullRequestCache.branch_ci_status(branch: str) -> CIStatusData` exists.

## Goal

For an issue that has a branch but no open PR (also when the PR lookup failed),
`assess.py` `_check_ci` reads CI through `pr_cache.branch_ci_status(branch)`
instead of the live `CIResultsManager.get_latest_ci_status(branch)`. On an
unchanged branch this makes no per-branch request. The hub re-assesses such
issues every 2 minutes, so this saves most of its no-PR CI requests.

## Architectural / design changes

- **One CI source for PR health.** `assess_pr` reads every CI status through
  the run-scoped `PullRequestCache`: `ci_status(pr, issue)` with a PR,
  `branch_ci_status(branch)` without one. `CIResultsManager` is no longer used
  by PR health at all.
- **`ci_manager` parameter removed** from `assess_pr` and `_check_ci`. The two
  callers (`workflows/pr_health/checks.py` `check_pr_health`, hub
  `hub/core/sources/pr_health.py` `_assess_repo`) stop building a
  `CIResultsManager` and stop importing it.
- **Error model of the no-PR path.** `branch_ci_status` raises instead of
  returning `lookup_failed`. The `if pr is None and status.get("lookup_failed")`
  branch is removed; the existing broad `except` → `_failed(health, "ci",
  "check CI status", …)` records `"ci"` and now logs the failure at `log_level`
  (behaviour change: previously silent). Rate limits still propagate
  (`_failed` calls `raise_if_rate_limited` first).
- **PR lookup failed** (`find_pr` raised, `"pr"` recorded): `_check_ci` runs the
  no-PR branch as before, now with `branch_ci_status` (KISS). No CI value is
  promised in that case — with the real cache it usually fails too.
- **Refresh does not bypass branch CI.** `bypass_prs` covers known PRs only; a
  forced refresh of a no-PR issue may serve stored branch CI until the branch's
  run marker moves. Documented, accepted.
- **Unchanged:** live callers `workflow_steps/ci_polling.py`,
  `workflow_steps/merge.py`, `workflow_steps/merge_alerts.py`,
  `workflows/create_pr/post_creation.py`; `vulture_whitelist.py`; the
  `mcp_workspace_github.py` shim (already re-exports `PullRequestCache`);
  import-linter / tach contracts.

## Files modified

No files or folders are created (besides these plan files).

### Step 1 — code + tests (one commit)

Source:
- `src/mcp_coder/workflows/pr_health/assess.py`
- `src/mcp_coder/workflows/pr_health/checks.py`
- `src/mcp_coder/hub/core/sources/pr_health.py`

Tests:
- `tests/workflows/pr_health/test_assess.py`
- `tests/workflows/pr_health/test_assess_full_mode.py`
- `tests/workflows/pr_health/_review_comments_helpers.py`
- `tests/workflows/pr_health/test_checks.py`
- `tests/workflows/pr_health/test_checks_alerts.py`
- `tests/workflows/pr_health/test_checks_escalations.py`
- `tests/workflows/pr_health/test_checks_pr_cache.py`
- `tests/workflows/pr_health/test_checks_rate_limit.py`
- `tests/workflows/pr_health/test_checks_selection.py`
- `tests/workflows/pr_health/test_checks_untrusted_warnings.py`
- `tests/workflows/pr_health/test_checks_warm_cache.py`
- `tests/hub/core/sources/test_pr_health.py`

### Step 2 — docs (one commit)

- `docs/hub/data-model.md`
- `docs/hub/data-inventory/pr.md`
- `docs/hub/data-inventory/hub-memory-and-settings.md`
- `docs/repository-setup/github.md`

## Steps

1. [step_1.md](./step_1.md) — `_check_ci` uses `branch_ci_status`; remove
   `ci_manager`; update tests and docstrings.
2. [step_2.md](./step_2.md) — update the markdown docs that describe the no-PR
   CI path as live / uncached.
