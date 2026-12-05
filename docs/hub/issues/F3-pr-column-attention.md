<!--
title: Hub: PR column and attention colours
repo: MarcusJellinghaus/mcp_coder
labels: [enhancement, github pull request]
step: F3
depends_on: [H1a, G3]
blocks: [F9, F11]
-->

**Blocked by** {{H1a}}, {{G3}}. Part of epic {{EPIC}} (step F3). {{MW3}} (W-6) is a soft dependency: `approved` stays `None` (no "approved" state) until it has merged.

## Purpose

PR state is only visible on GitHub, and nothing tells me which rows need me versus which the bots will fix. After this issue every row with a PR shows its number and health flags, and each row gets an attention colour: yellow (automation handles it), red (needs me, a process covers it), dark red (I have to look).

## Scope

- **Fact source** `hub/core/sources/pr_health.py` (`FactSource`): for open issues whose status label is in the PR range (internal ids `pr_created`, `merge_conflict`, `fixing_merge_conflict`, `merge_conflict_failed`, `pr_merge_conflict`, `failing_ci`, `fixing_ci`, `ci_fix_failed`, `pr_ci_failed`, `pr_review_comments`, `merge_failed`), call G3's read-only `assess_pr(...) -> PrHealth`. Held issues are assessed too (display only; `check_pr_health` skips them, so the coordinator's private selection is not reused). Runs after each issue-cache poll. Cost (verified in `caching/pull_requests.py`): slot fingerprints are the issue's `updated_at` plus head SHA, PR `updated_at` or base tip; final results are kept up to 6 h, so a PR whose results are all final costs no call; non-final results (CI running, mergeable unknown) are never stored and re-fetched on every call; the open-PR list is re-fetched once older than 60 s. So the source re-assesses a PR with a non-final result at most every 2 min (constant), and keeps the last `PrHealth` in between. The same throttle covers a PR-range issue whose branch has no open PR: `_check_ci` then reads CI live through `ci_manager.get_latest_ci_status(branch)`, uncached. Part `PR: PartKey[PrPart]`; fields and derived states: [data-model.md](../data-model.md) §4.6. `merged` comes from the label only (closed PRs are not listed; no PR number kept). Load / save the caches once per poll, as `check_pr_health` does. Never writes labels.
- **Label data** (D-22): new optional field `attention` (`"yellow"` / `"red"` / `"dark_red"`) on `workflow_labels` entries in `src/mcp_coder/config/labels.json`, filled with the initial data in the table below. A label without the field gives no attention from the label.
  - `config/label_config.py`: `load_labels_config()` checks only that `workflow_labels` exists, and `validate_labels_config()` never looks at unknown per-label keys, so the field already loads, but a mistyped value would pass silently. Add to `validate_labels_config()`: `attention`, when present, is one of the three values. Add an accessor, e.g. `get_label_attention(labels_config) -> dict[str, str]` (internal id → level).
  - `gh-tool define-labels` sends only name, colour and description (`define_labels.py`), so GitHub is unaffected.
  - `src/mcp_coder/config/labels_schema.md`: a row for `attention` in the workflow-label field table.
  - Tests (`tests/config/test_label_config.py`): an invalid value is rejected; the bundled config gives every `"failure": true` label an `attention`.
  - **Shared files:** `labels.json` with G4 and S1; `label_config.py` and `labels_schema.md` with G4 and S1 (`promotes_to`, D-09). Different entries; whoever merges second rebases.
- **Contributor** `hub/core/assess/attention.py`: pure, from the status label's `attention` (`labels.json` via `load_labels_config`), `PrHealth`, and the other contributors' levels. The row's attention is the highest level any contributor emits (F2's mismatch emits dark red the same way); each level comes with its reason line (R-15).
- **Column spec** `hub/core/columns/pr.py` (pure, H1a's `ColumnSpec`): `#518` plus flags; tooltip lists each flag with its source; double-click → `open_pr`. Empty until the issue has a PR.
- **Action** `hub/core/actions/open_pr.py`: opens the PR URL; applies when the row has a PR.
- **Row colouring**: H1b already renders `RowView.attention` as the row tint; F3 only emits levels. The Status cell keeps the label's GitHub hex `color` from `labels.json` (H1a, R-11); hex colours never decide attention.

### PR flags

| Flag | From |
|---|---|
| merge conflict | `PrHealth` conflict (`mergeable_state == "dirty"`) |
| CI failing / CI running | `PrHealth` CI (latest run `completed` + not `success` / not completed) |
| code-scanning alerts | `PrHealth` alerts (`final` and non-empty, trusted author only) |
| review feedback / changes requested | `PrHealth` feedback (trusted unresolved threads, new changes-requested or comments after the watermark) |
| untrusted feedback | `PrHealth.untrusted_feedback` (G3 turns today's WARNING in `_check_review_comments` into a field) |
| approved | `PrHealth.approved` (G3 adds it from the PR's reviews) |
| auto-merge pending | repo `auto_merge = true` in `config.toml` and a create-pr / fix-ci / fix-conflict build of the issue running (F2's Jenkins part; without it, no such state); those builds are the only place `run_auto_merge` runs |
| merge failed | label `status-99f:merge-failed` |
| merged | label `status-99:merged` (PR closed and no longer listed: state only, no number) |
| no PR (branch not found / ambiguous) | `PrHealth.branch_status` (G3): why line, e.g. "no PR: branch ambiguous"; empty cell |

### Attention mapping (R-45..R-47, D-22)

"Label data" is the initial `attention` value in `labels.json`; "code" is a rule in the contributor.

| Level | Label data (`attention`) | Code rules |
|---|---|---|
| Yellow — automation handles it | `merge_conflict`, `fixing_merge_conflict`, `failing_ci`, `fixing_ci` (71/72/81/82) | `status-10` with `PrHealth` conflict or failing CI (the coordinator escalates on its next cycle). |
| Red — needs me, a process covers it | `pr_review_comments` (91, `/pr_comment_triage`); every `"failure": true` label (03f*, 06f*, 09f*, 14f*, 17f*, 73, 74, 83, 84) except `merge_failed` | `status-10` with trusted feedback or alerts not yet escalated. |
| Dark red — no process, I look | `merge_failed` (99f) | More than one `status-*` label (rule of `_log_multiple_status_labels` / `watch_labels.status_labels`) and a `status-*` label not in `labels.json` (both emitted by H1a's `status` contributor); more than one session for the issue (H1a's `sessions` part); untrusted PR author or feedback; F2's mismatch / stuck bot label. |
| none | every other label (01, 01b, 02, 04, 07, 10, …) | Everything else, including normal human steps — R-23 priority handles those. |

## Requirements covered

- R-40 PR column with the number; double-click opens it.
- R-41 Flags (conflict, failing CI, alerts, review feedback, merge failed) and states (CI running, approved, auto-merge pending, merged), from the coordinator's PR-health checks.
- R-45 Yellow, R-46 Red, R-47 Dark red, per the table above: label data plus code rules.

## Out of scope

- Merge button (F9).
- Notifications on red / dark red (F11).
- Label / Jenkins mismatch rules (F2; only consumed here).
- Writing escalation labels (coordinator / F4).

## Acceptance criteria

- [ ] Rows from status 10 onward show their PR number; double-click opens the PR.
- [ ] Each flag in the table appears with a tooltip line; no label is written by the hub.
- [ ] Polling an unchanged issue whose PR results are all final makes no GitHub call (cache slot hit); a PR with CI running is re-assessed at most every 2 min.
- [ ] `labels.json` carries the initial `attention` values; `validate_labels_config()` rejects an unknown value; the bundled config validates.
- [ ] Attention levels follow the mapping table; table-driven tests cover every row of it, including "highest level wins" across contributors; changing a label's `attention` in a test config changes the level without code changes.
- [ ] A PR lookup failure (`PrHealth.lookup_error`, including a failed CI lookup on the no-PR path) greys the PR cell and keeps the last value, without blocking other rows.
- [ ] `hub.core` parts tested without a display, including the PR column's text / colour / tooltip / sort key.
- [ ] One `hub_ui_integration` test: PR column, row tint and `open_pr` in the context menu on a scripted snapshot (H1b fixtures).

## Decisions

- `approved` and `untrusted_feedback` are fields of G3's `PrHealth`; F3 adds only the states G3 doesn't assess: auto-merge pending, merged, merge failed (from config and labels).
- The hub polls full `PrHealth` (`first_hit_only=False`): final results from the cache slots, non-final ones throttled to every 2 min (architecture §4).
- D-22 (decided): attention from the per-label `attention` field in `labels.json` plus the code rules above; not from hex colours or `vscodeclaude.color`.
- Contract with H1a: contributors emit (level, reason); the row takes the highest level. Check H1a's `RowView` before starting.

## Dependencies / references

- Read first: docs/hub/requirements.md (Pull requests, Attention colours), docs/hub/architecture.md (§3 Core model and Extension points), docs/hub/open-decisions.md (D-22).
- Code: `workflows/pr_health/checks.py` (`check_pr_health`, `_check_*` order and trust rules; G3 splits out `assess_pr`), `config/labels.json` (`category`, `failure`, new `attention`), `config/label_config.py` (`load_labels_config`, `validate_labels_config`), `config/labels_schema.md`, `workflow_steps/merge.py` (`is_real_green`).
- Epic {{EPIC}}; depends on {{H1a}}, {{G3}} ({{MW3}} soft, for `approved`); its `hub_ui_integration` test uses {{H1b}}'s fixtures; blocks {{F9}}, {{F11}}.
