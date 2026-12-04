<!--
title: Hub: PR column and attention colours
repo: MarcusJellinghaus/mcp_coder
labels: [enhancement, github pull request]
step: F3
depends_on: [H1, G3, MW3]
blocks: [F9, F11]
-->

**Blocked by** {{H1}}, {{G3}}, {{MW3}} (approval state, W-6). Part of epic {{EPIC}} (step F3).

## Purpose

PR state is only visible on GitHub, and nothing tells me which rows need me versus which the bots will fix. After this issue every row with a PR shows its number and health flags, and each row gets an attention colour: yellow (automation handles it), red (needs me, a process covers it), dark red (I have to look).

## Scope

- **Fact source** `hub/core/sources/pr_health.py` (`FactSource`): for open issues whose status label is in the PR range (internal ids `pr_created`, `merge_conflict`, `fixing_merge_conflict`, `merge_conflict_failed`, `pr_merge_conflict`, `failing_ci`, `fixing_ci`, `ci_fix_failed`, `pr_ci_failed`, `pr_review_comments`, `merge_failed`), call G3's read-only `assess_pr(...) -> PrHealth`. Held issues are assessed too (display only; `check_pr_health` skips them). Runs after each issue-cache poll; `PullRequestCache` / `BranchLookupCache` slots are keyed on the issue's `updated_at`, so unchanged issues cost no GitHub call. Load / save the caches once per poll, as `check_pr_health` does. Never writes labels.
- **Contributor** `hub/core/assess/attention.py`: pure, from status label (`labels.json` via `load_labels_config`), `PrHealth`, and the other contributors' levels. The row's attention is the highest level any contributor emits (F2's mismatch emits dark red the same way); each level comes with its reason line (R-15).
- **Column spec** `hub/ui/columns/pr.py`: `#518` plus flags; tooltip lists each flag with its source; double-click → `open_pr`. Empty until the issue has a PR.
- **Action** `hub/core/actions/open_pr.py`: opens the PR URL; applies when the row has a PR.
- **Row colouring** in `hub/ui`: attention level → background tint of the row (three fixed colours, legend in the tooltip of the Next Action header). The core only emits the level.

### PR flags

| Flag | From |
|---|---|
| merge conflict | `PrHealth` conflict (`mergeable_state == "dirty"`) |
| CI failing / CI running | `PrHealth` CI (latest run `completed` + not `success` / not completed) |
| code-scanning alerts | `PrHealth` alerts (`final` and non-empty, trusted author only) |
| review feedback / changes requested | `PrHealth` feedback (trusted unresolved threads, new changes-requested or comments after the watermark) |
| untrusted feedback | `PrHealth.untrusted_feedback` (G3 turns today's WARNING in `_check_review_comments` into a field) |
| approved | `PrHealth.approved` (G3 adds it from the PR's reviews) |
| auto-merge pending | repo `auto_merge = true` in `config.toml` and CI running or green |
| merge failed | label `status-99f:merge-failed` |
| merged | label `status-99:merged` (PR closed, so number only if seen earlier) |

### Attention mapping (R-45..R-47)

| Level | Condition |
|---|---|
| Yellow — automation handles it | Label internal id `merge_conflict`, `fixing_merge_conflict`, `failing_ci`, `fixing_ci` (71/72/81/82); or label `status-10` with `PrHealth` conflict or failing CI (the coordinator escalates on its next cycle). |
| Red — needs me, a process covers it | Label `status-91:pr-review-comments` (`/pr_comment_triage`); or `status-10` with trusted feedback or alerts not yet escalated; or any label with `"failure": true` and `vscodeclaude.commands` (03f*, 06f*, 09f*, 14f*, 17f*, 73, 74, 83, 84), except `merge_failed`. |
| Dark red — no process, I look | `status-99f:merge-failed`; more than one `status-*` label (rule of `_log_multiple_status_labels` / `watch_labels.status_labels`); a `status-*` label not in `labels.json`; untrusted PR author or feedback; F2's mismatch / stuck bot label. |
| none | Everything else, including normal human steps (01, 04, 07, 10 green) — R-23 priority handles those. |

The yellow set is a constant of internal ids in the contributor; `labels.json` has no "attention" field, and none is added here (keeps G4 / S1 the only writers of that file).

## Requirements covered

- R-40 PR column with the number; double-click opens it.
- R-41 Flags (conflict, failing CI, alerts, review feedback, merge failed) and states (CI running, approved, auto-merge pending, merged), from the coordinator's PR-health checks.
- R-45 Yellow, R-46 Red, R-47 Dark red, per the table above.

## Out of scope

- Merge button (F9).
- Notifications on red / dark red (F11).
- Label / Jenkins mismatch rules (F2; only consumed here).
- Writing escalation labels (coordinator / F4).

## Acceptance criteria

- [ ] Rows from status 10 onward show their PR number; double-click opens the PR.
- [ ] Each flag in the table appears with a tooltip line; no label is written by the hub.
- [ ] Polling an unchanged issue makes no GitHub call (cache slot hit).
- [ ] Attention levels follow the mapping table; table-driven tests cover every row of it, including "highest level wins" across contributors.
- [ ] A PR lookup failure greys the PR cell and keeps the last value, without blocking other rows.
- [ ] `hub.core` parts tested without a display.

## Decisions

- `approved` and `untrusted_feedback` are fields of G3's `PrHealth`; F3 adds only the states G3 doesn't assess: auto-merge pending, merged, merge failed (from config and labels).
- The hub polls full `PrHealth` (`first_hit_only=False`) per PR cache-slot expiry, not every issue poll (architecture §4).
- To settle in analysis: failure labels as red (session with `/check_branch_status` opens) vs. dark red. R-47 names only "merge failed" explicitly; proposal keeps the rest red.
- Contract with H1: contributors emit (level, reason); the row takes the highest level. Check H1's `RowView` before starting.

## Dependencies / references

- Read first: docs/hub/requirements.md (Pull requests, Attention colours), docs/hub/architecture.md (§3 Core model and Extension points).
- Code: `workflows/pr_health/checks.py` (`check_pr_health`, `_check_*` order and trust rules; G3 splits out `assess_pr`), `config/labels.json` (`category`, `failure`, `vscodeclaude.commands`), `config/label_config.py`, `workflow_steps/merge.py` (`is_real_green`).
- Epic {{EPIC}}; depends on {{H1}}, {{G3}}; blocks {{F9}}, {{F11}}.
