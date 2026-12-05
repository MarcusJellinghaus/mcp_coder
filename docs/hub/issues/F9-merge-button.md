<!--
title: Hub: Merge button on a green, mergeable PR
repo: MarcusJellinghaus/mcp_coder
labels: [enhancement, github pull request]
step: F9
depends_on: [F3]
blocks: []
-->

**Blocked by** {{F3}}. Part of epic {{EPIC}} (step F9).

## Purpose

A PR that is green and mergeable still needs a trip to GitHub to merge. After this issue the row's one inline action is **Merge**; one click squash-merges with the same guards as the bot's auto-merge and moves the issue to `status-99:merged`, visible at once.

## Scope

- **Action** `hub/core/actions/merge.py`, registered in H1's action registry with `inline=True` (H1 renders it as the row's inline button and in the context menu) and `long_running=True`: `_check_alert_gate` can poll for CodeQL for minutes (`_wait_for_code_scanning` sleeps between attempts), so it runs on H1's separate single-thread executor and never starves the sources. Applies only when F3's `PrHealth` says green and mergeable: CI passed on the PR head, no conflict, no open code-scanning alert, no unresolved feedback / changes requested. Hidden otherwise (clutter-free).
- **Reuse `workflow_steps/merge.py`**: `is_real_green`, `_check_alert_gate` (waits for CodeQL, refuses open alerts), the squash merge with `sha=` (HEAD SHA guard) and `MergeOutcome` → label ids `merged` / `merge_failed` / `pr_created`.
- **Gap: merge.py assumes a local checkout.** `run_auto_merge(project_dir, branch, verified_sha=...)` builds `PullRequestManager(project_dir)` / `CIResultsManager(project_dir)`, calls `get_latest_commit_sha(project_dir)` when no `verified_sha` is given, and on `dirty` / `behind` rebases and pushes in `project_dir` (`_attempt_rebase_and_push`). `finish_auto_merge` → `apply_final_label(project_dir, ...)` → `IssueManager(project_dir=...)`. The hub has no checkout per repo. Refactor so the managers can be built from `repo_url` (the mcp-workspace managers already accept it) and the rebase retry is optional; the hub path passes the head SHA F3 saw green as `verified_sha` and skips the rebase (a `dirty` / `behind` PR is the coordinator's `status-71` path). create-pr, fix-ci and fix-conflict keep their behaviour and tests.
- **HEAD guard in the hub**: before merging, re-read the PR head; if it differs from the SHA shown green → no merge, no label, row refreshes, message "PR changed since it was checked".
- **Confirmation** dialog ("Squash-merge PR #N into <base>?") — the only irreversible hub action.
- **Labels** (R-72): `merged` → `status-99:merged`, `merge_failed` → `status-99f:merge-failed` plus the failure comment (`build_failure_comment`), both from `status-10:pr-created`. Written via `apply_final_label`, then into the cache with `update_issue_labels_in_cache` — no re-read. Honour the repo's `update_issue_labels` / `post_issue_comments` settings like the workflows do.
- Runs on a worker thread; the row shows "merging…" until the future completes. One log line per merge (issue, PR, SHA, outcome).

## Requirements covered

- R-42 Merge button only on a green, mergeable PR; squash, HEAD SHA guard, code-scanning check, `status-99`.
- R-72 Labels the hub writes go straight into the cache.
- R-83 (style) one log line per action.

## Out of scope

- PR flags and the green / mergeable assessment: F3 (G3).
- Rebasing a behind / conflicting PR: coordinator escalation (`status-71`), run by F4 or `mcp-coder coordinator`.
- Changing the repo's `auto_merge` setting (config is hand-edited; F1 shows it read-only).

## Acceptance criteria

- [ ] Merge appears as the inline action only on rows whose `PrHealth` is green and mergeable; never on held rows or rows without a PR.
- [ ] A click asks for confirmation, then squash-merges at the SHA shown green; a moved head aborts without merge and without a label change.
- [ ] An open code-scanning alert or a failed alert check blocks the merge, with the reason in the row tooltip and the log.
- [ ] Success → `status-99:merged` on GitHub and in the cache in the same snapshot; failure → `status-99f:merge-failed` plus failure comment.
- [ ] `merge.py` works without a local checkout for the hub path; create-pr / fix-ci / fix-conflict tests unchanged and green.
- [ ] `hub.core` unit tests cover: applies / does not apply, head moved, each `MergeOutcome`, cache write; a slow merge does not delay source polls (long-running executor).
- [ ] One `hub_ui_integration` test: the Merge inline button and its confirmation on a scripted snapshot, run through the fake action runner (H1 fixtures).

## Decisions

- Show Merge also when the repo has `auto_merge = true`? Recommended: yes — the bot only merges right after CI; a PR that turns green later (feedback resolved) needs the button. Settle in analysis.
- Offer Merge on `status-99f:merge-failed` once the PR is green again? Settle in analysis.

## Dependencies / references

- Read first: `docs/hub/requirements.md` (R-42, R-72), `docs/hub/architecture.md` (§3 Extension points: action registry; §4 Runtime).
- Code: `src/mcp_coder/workflow_steps/merge.py`, `src/mcp_coder/workflow_utils/label_transitions.py` (`apply_final_label`), callers in `workflows/create_pr/post_creation.py`, `workflows/fix_ci/core.py`, `workflows/fix_conflict/core.py`.
- Epic {{EPIC}}; depends on {{F3}} (PrHealth, PR column). Context menu, inline button and long-running executor come from H1.
