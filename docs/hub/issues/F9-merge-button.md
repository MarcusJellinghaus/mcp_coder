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

- **Action** `hub/core/actions/merge.py`, registered in H1a's action registry with `inline=True` (H1b renders it as the row's inline button and in the context menu) and `long_running=True`: `_check_alert_gate` can poll for CodeQL for minutes (`_wait_for_code_scanning` sleeps between attempts), so it runs on H1a's separate single-thread executor and never starves the sources. Applies only when F3's `PrHealth` says green and mergeable: CI passed on the PR head, no conflict, not draft, `mergeable_state` not `behind` / `blocked`, no open code-scanning alert, no unresolved feedback / changes requested. Hidden otherwise (clutter-free).
- **Reuse `workflow_steps/merge.py`**: `run_auto_merge(..., verified_sha=<head SHA F3 saw green>)` then `finish_auto_merge(..., from_label_id="pr_created", update_issue_labels=…, post_issue_comments=…)` from the repo config, exactly as the workflows call them. Both already cover the merge: with `verified_sha`, `run_auto_merge` re-reads the PR head and returns `pr_created` (no merge) when it moved, then passes the alert gate and squash-merges with `sha=` (GitHub refuses a moved head); `finish_auto_merge` writes the final label, posts the failure comment and honours both repo settings.
- **New in `merge.py`** (behaviour for workflow callers unchanged; create-pr, fix-ci and fix-conflict keep their tests):
  - a `repo_url` alternative to `project_dir` through the whole chain the hub path uses — `run_auto_merge`, `_pr_head_sha`, `_wait_for_code_scanning` / `_check_alert_gate` (`CIResultsManager`, `PullRequestManager`), `finish_auto_merge`, `apply_final_label` (`label_transitions.py`), `build_failure_comment`, `post_issue_comment`; `IssueBranchManager(repo_url=…)` is already used that way in `update_workflow_label`, the analysis checks the other managers;
  - the rebase retry skippable: the hub never rebases (no checkout); a `dirty` / `behind` PR is the coordinator's `status-71` path, so the attempt-1 failure ends as `merge_failed` without polling for a rebase.
- **Outcomes**: `merged` → `status-99:merged`; `merge_failed` → `status-99f:merge-failed` plus failure comment (both via `finish_auto_merge`). `pr_created` (head moved, open alert, rate limit, 429) → the hub skips `finish_auto_merge` (the label stays `status-10`), row refreshed, message with the reason ("PR changed since it was checked", "open code-scanning alert"). `failing_ci` / `pr_merge_conflict` do not occur with `verified_sha` and the rebase skipped.
- **Confirmation** through the action's `confirm` text ("Squash-merge PR #N into <base>?", base from the PR's own `base_branch`) — the only irreversible hub action.
- **Cache** (R-72): after a label write, `update_issue_labels_in_cache` (status-10 → the final label) — no re-read.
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
- [ ] A click asks for confirmation, then squash-merges at the SHA shown green; a moved head aborts without merge and without a label change (`run_auto_merge`'s own head check, no second check in the hub).
- [ ] An open code-scanning alert or a failed alert check blocks the merge, with the reason in the row tooltip and the log.
- [ ] Success → `status-99:merged` on GitHub and in the cache in the same snapshot; failure → `status-99f:merge-failed` plus failure comment.
- [ ] `merge.py` works without a local checkout for the hub path; create-pr / fix-ci / fix-conflict tests unchanged and green.
- [ ] `hub.core` unit tests cover: applies / does not apply, head moved, each `MergeOutcome`, cache write; a slow merge does not delay source polls (long-running executor).
- [ ] One `hub_ui_integration` test: the Merge inline button and its confirmation on a scripted snapshot, run through the fake action runner (H1b fixtures).

## Decisions

- Show Merge also when the repo has `auto_merge = true`? Recommended: yes — the bot only merges right after CI; a PR that turns green later (feedback resolved) needs the button. Settle in analysis.
- Offer Merge on `status-99f:merge-failed` once the PR is green again? Settle in analysis.

## Dependencies / references

- Read first: `docs/hub/requirements.md` (R-42, R-72), `docs/hub/architecture.md` (§3 Extension points: action registry; §4 Runtime).
- Code: `src/mcp_coder/workflow_steps/merge.py`, `src/mcp_coder/workflow_utils/label_transitions.py` (`apply_final_label`), callers in `workflows/create_pr/post_creation.py`, `workflows/fix_ci/core.py`, `workflows/fix_conflict/core.py`.
- Epic {{EPIC}}; depends on {{F3}} (PrHealth, PR column). Long-running executor and action registry come from H1a; context menu, inline button and confirmation dialog from H1b.
