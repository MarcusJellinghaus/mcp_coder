# Step 2 — Docs: the no-PR CI path goes through the PR cache

One commit, markdown only. Requires Step 1 to be committed.

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_2.md`).
> Implement Step 2 only: update the four markdown files exactly as listed.
> Touch only the sentences / table cells named here; no other clean-up.
> Make exactly one commit.

## WHERE / WHAT

If a quoted text is not found verbatim, apply the same change to the current
wording of that sentence or cell.

### `docs/hub/data-model.md` (§4.6 Pull request, "Source:" paragraph)

- Refresh sentence: after "…loading `PullRequestCache` with `bypass_prs` and
  invalidating the branch entry;" insert "branch CI of an issue without a PR is
  not bypassed and is served until the branch's run marker moves;" (before
  "marks are put back …").
- Replace
  "**Without an open PR, `_check_ci` reads CI live through `ci_manager.get_latest_ci_status(branch)`, uncached (verified `checks.py`)**: the same 2-min throttle applies to those issues."
  with
  "Without an open PR (also after a failed PR lookup), `_check_ci` reads CI through `PullRequestCache.branch_ci_status(branch)`: keyed by branch, fingerprint = the branch's run marker, only final results and \"no runs\" are stored; a no-PR result is never final, so the same 2-min throttle applies to those issues."

### `docs/hub/data-model.md` (§5.3 table, `PR / branch` row)

- In the source cell, replace "`PrHealth.lookup_error` (G3; incl. `CIStatusData.lookup_failed`)"
  with "`PrHealth.lookup_error` (G3; incl. `\"ci\"` when the branch-CI lookup raises)".

### `docs/hub/data-inventory/pr.md` (table rows)

- `ci_run` row:
  - "Produced today by": `PullRequestCache.ci_status` (`caching/pull_requests.py`, `_fetch_ci_status` in `caching/_pr_fetch.py`); without a PR `PullRequestCache.branch_ci_status`
  - "Stored / cached": slot `ci`, stored only when every run is completed; without a PR a branch-CI entry keyed by branch (fingerprint = the branch's run marker), stored when final or "no runs"
  - "Refresh & cost": final: 0 calls; running: 1 list call each time; no-PR: 0 per-branch calls on an unchanged branch (plus the repo-wide run-marker listing once per snapshot), else 1 list call
  - "Notes / risks": no-PR results are never final: the 2-min throttle covers them (F3); Refresh does not bypass branch CI
- `ci_lookup_failed` row:
  - "Used today by": nobody (pr_health reads branch CI through `branch_ci_status`, which raises instead)
  - "Status": done: a branch-CI error → `PrHealth.lookup_error` `"ci"`
  - "Notes / risks": —
- `ci_run_url` row, "Produced today by": `_fetch_ci_status` (`caching/_pr_fetch.py`)

### `docs/hub/data-inventory/hub-memory-and-settings.md`

- "2-min throttle for non-final PRs and the uncached no-PR CI path (F3)" →
  "2-min throttle for non-final PRs and the no-PR branch-CI path (F3)".

### `docs/repository-setup/github.md` (Actions permission row)

- "Jenkins coordinator PR-health (`workflows/pr_health/assess.py`, `get_latest_ci_status`)"
  → "Jenkins coordinator PR-health (`workflows/pr_health/assess.py`, `PullRequestCache.ci_status` / `branch_ci_status`)".

## ALGORITHM / DATA

None — documentation only.

## Quality checks

No Python changes: mypy / ruff / pytest are not needed. Check with
`mcp__mcp-workspace__git` (`diff`) that only the four doc files changed.

## Commit

Paths: the four doc files above.

Message:

```
docs(pr_health): no-PR CI is read through the PR cache

Describe branch_ci_status for issues without a PR in the hub data
model and inventory, note that Refresh does not bypass branch CI,
and update the Actions permission reference.
```
