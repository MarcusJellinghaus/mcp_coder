<!--
title: pr_health: split a read-only assess_pr() from the label escalation
repo: MarcusJellinghaus/mcp_coder
labels: [refactor, Workflows, github pull request]
step: G3
depends_on: []
blocks: [F3]
-->

**Blocked by** nothing. Part of epic {{EPIC}} (step G3).

## Purpose

`workflows/pr_health/checks.py` decides and writes in one pass: each `_check_*` function both detects a problem and calls `_escalate`, which swaps the label on GitHub and in the cache. The hub's PR column ({{F3}}) needs the same verdicts without writing labels. After this issue `assess_pr()` returns a `PrHealth` result and writes nothing; `check_pr_health` builds on it and keeps its behaviour, its signature and its return value. No behaviour change for `mcp-coder coordinator`.

## Scope

Split `checks.py` (≈490 lines) in two:

**`workflows/pr_health/assess.py` (new, read-only):**
- `PrHealth` (frozen dataclass): issue number, branch, PR number (or none), `mergeable_state`, merge conflict, CI run status and conclusion (CI failed / running), `author_trusted`, open alerts (with `final`), trusted feedback found, `untrusted_feedback` (logins and items; today only a WARNING line), `approved` (latest review state per reviewer is APPROVED and none requests changes), and the checks that failed with a non-rate-limit error.
- `approved` needs PR review data that mcp-workspace doesn't return today (verified: `PRFeedback` has no approval field, `pr_types.py:83-92`; `_parse_changes_requested` drops non-`CHANGES_REQUESTED` review nodes, `_pr_feedback_sources.py:187`). The query `fetch_review_data` already sends fetches `latestOpinionatedReviews { nodes { state } }`, so APPROVED nodes are in the response: {{MW3}} (W-6) adds them to `PRFeedback` at no extra request. `approved` is `None` (unknown) until MW3 lands, then filled from the same `feedback` slot. Only filled with `first_hit_only=False` (the coordinator never needs it).
- `assess_pr(issue, *, branch_cache, pr_cache, ci_manager, trusted, review_label_name, created_label_name, first_hit_only) -> PrHealth | None` (`None` = no branch resolved, today's "skip").
- Moved here without their `_escalate` calls: `_resolve_pr_target`, `_review_comments_watermark`, and the detection parts of `_check_merge_conflict`, `_check_ci`, `_check_alerts`, `_check_review_comments`. Each still swallows non-rate-limit errors with today's warning line and re-raises `GitHubRateLimitError`.
- `escalation_target(health) -> str | None`: the label internal id, in today's fixed order merge conflict → failing CI → alerts → review feedback.
- Takes no `IssueManager`; imports neither `update_workflow_label` nor `update_issue_labels_in_cache`.

**`workflows/pr_health/checks.py` (stays, escalation):**
- Selection (open, `status-10:pr-created`, no `ignore_reason`), setup (`IssueManager`, `CIResultsManager`, `BranchLookupCache.load`, `PullRequestCache.load`, `get_trusted_commenters`, label lookups), `_escalate`, the save-in-`finally`, and `check_pr_health`.
- Per issue: `assess_pr(..., first_hit_only=True)` → `escalation_target` → `_escalate` → the untrusted-author / untrusted-feedback WARNING lines from `PrHealth` data.
- Selection stays private to `checks.py`: {{F3}} selects a wider set (every PR-range label, held issues included, display only), so the coordinator's selection is not shared.
- `__init__.py` exports `PrHealth`, `assess_pr`, `escalation_target` next to `PR_CREATED_LABEL`, `check_pr_health`.

**Same behaviour, made explicit:**
- `first_hit_only=True` stops at the first hit, as today: no alerts, feedback or label-events calls once a conflict or failing CI is found. Same GitHub call count per poll.
- A hit whose label update fails still ends that issue's checks (today the `_check_*` returns `True` once a hit is detected, whatever `_escalate` did).
- Alerts and review feedback are checked only for a trusted PR author; the "untrusted PR author" WARNING comes once per issue, from the review-comments step, as today.
- Log lines (`PR-health: <repo> #<n> → <label>`, "Failed to check …", untrusted warnings) keep their text, level and order.

**Tests (`tests/workflows/pr_health/`):**
- End-to-end `check_pr_health` tests stay and must pass unchanged: `test_checks_escalations.py`, `test_checks_selection.py`, `test_checks_pr_cache.py`, `test_checks_rate_limit.py`, `test_checks_warm_cache.py`, the `check_pr_health` cases in `test_checks.py` and `test_checks_alerts.py`. Only patch targets may change: `CHECKS = "mcp_coder.workflows.pr_health.checks"` stays right for names still used in `checks.py`; names read only by `assess.py` need an `ASSESS` target.
- Unit tests of the private checks call them with `issue_manager` and `escalated` today: `_check_ci`, `_check_merge_conflict`, `_resolve_pr_target` (`test_checks.py`), `_check_review_comments`, `_review_comments_watermark` (`test_checks_review_comments.py`, `test_checks_review_comments_trust.py`), `_check_alerts` (`test_checks_alerts.py`). Rewrite them against `assess_pr` / the detection helpers (assert on `PrHealth` fields, and that no label is written); keep every case.
- New: `assess_pr` with `first_hit_only=False` fills every field (conflict and failing CI and feedback on one PR); `escalation_target` table test.
- `conftest.py` patches `checks.update_issue_labels_in_cache` — stays valid.

**Architecture config:** none (same package, same imports).

## Requirements covered

- R-41 (data layer): conflict, failing CI, code-scanning alerts, unresolved review comments / changes requested, CI running — same checks as the coordinator.
- R-41 (data layer): approved (new field). Auto-merge pending, merged and merge failed come from config and labels in F3.
- R-45, R-47 (data layer): yellow for conflict / failing CI; dark red for untrusted PR feedback.
- N-03: decision logic UI-free and unit-tested.

## Out of scope

- PR column, flags and attention colours → {{F3}}.
- Approved, auto-merge pending, merged and merge-failed states (R-41) — not computed by `pr_health` today; {{F3}} adds them.
- Merge button → {{F9}}.
- Moving the `check_pr_health` call site → {{G1}} (signature unchanged, so G1 and G3 don't conflict).

## Acceptance criteria

- [ ] `assess_pr` writes no labels and no cache entries; `assess.py` has no `IssueManager` parameter and imports no label-writing function.
- [ ] `check_pr_health(repo_name, repo_config, all_cached_issues) -> dict[int, str]` unchanged in signature, return value, label writes, cache writes, log lines and GitHub calls per poll.
- [ ] End-to-end `check_pr_health` tests pass with patch-target changes only.
- [ ] `assess_pr(first_hit_only=False)` reports all findings of one PR.
- [ ] Both modules under 600 lines; pylint, mypy, pytest, tach, lint-imports, vulture pass.

## Decisions

- D-94: existing rules are called, not rewritten.
- The hub calls `first_hit_only=False`; final results come from the PR cache slots, non-final ones (CI running, mergeable unknown) are re-fetched on every call, so {{F3}} throttles those PRs (architecture §4). The coordinator keeps `first_hit_only=True`.
- Open, settle in analysis: `first_hit_only` flag vs. two entry points; exact `PrHealth` field names. Approval state: settled, comes from MW3's W-6.

## Dependencies / references

- Read first: docs/hub/requirements.md (Pull requests, Attention colours), docs/hub/architecture.md (§2 `workflows/pr_health` row, §4 Pollers, §10 Risks "PR-health checks write labels as they go").
- Epic {{EPIC}}; depends on nothing; blocks {{F3}}.
