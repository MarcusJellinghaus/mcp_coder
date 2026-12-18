# #1923 — Repo security alerts and "Comment" reviews in hub and coordinator

Part of epic #1918. Data comes from mcp-workspace#502 / #504 (`commented_reviews`,
`get_repo_alerts`, `RepoAlerts.fetched_at`, `RepoAlertKind.severity_counts`).

## Goals

1. "Comment" reviews (`PRFeedback.commented_reviews`) count as trusted review feedback
   in the one shared check `_check_review_comments` → hub PR cell, hub Merge gate and
   coordinator status-10 → status-91 escalation all see them.
2. Repo-level security alerts (Dependabot, secret scanning, code scanning on the
   default branch) become visible: a hub footer segment + "Security alerts" dialog, and a
   change-detected WARNING in the coordinator.

## Architecture / design changes

### Shared layer (`workflows/pr_health/`)
- `assess.py`: new `PrHealth.trusted_comment_reviews`; `_check_review_comments` filters
  "Comment" reviews **once, up front** (drop `[bot]`, drop ❌-marked bodies, keep trusted
  only, on PR rows also `_counts_on_pr_row`), then reuses the existing `newer()`
  watermark filter. Untrusted "Comment" reviews never reach `untrusted_feedback`. The
  count joins the `trusted_feedback` sum, so escalation and Merge gating need no change.
- New `repo_alerts.py`: one pure `summarize(RepoAlerts) -> AlertsSummary` used by both the
  hub and the coordinator — counts per kind (`100+` when truncated), red/yellow verdict
  and worst-severity rank from `severity_counts` (never `items`), unreadable kinds, a
  change-detection `signature` (no `fetched_at`, no items) and the text line
  `2 Dependabot (1 high), 1 secret`.

### mcp-workspace shim
- `mcp_workspace_github.py` re-exports `RepoAlerts`, `RepoAlertKind`, `RepoAlertItem`,
  `get_repo_alerts` from the `caching.repo_alerts` submodule (package does not export them).

### Hub
- New source `sources/repo_alerts.py` (`cost="github"`, interval 3650 days, no `after`):
  one global fact `REPO_ALERTS: Mapping[RepoName, RepoAlertsEntry]`. The source keeps its
  own last result (`self._entries`, `None` = never read): a non-full poll with data held
  returns `SourceResult()` (no request); a full poll (Shift+F5 / dialog Refresh) reads with
  `force=True`; a per-repo non-rate-limit error keeps that repo's previous alerts and
  attaches the error; a rate limit raises (engine keeps the old fact, sets `Fact.error`).
  Registered in `SOURCES` and `FOOTER_ONLY_SOURCES`.
- Footer click plumbing (new, generic): `action: str | None = None` as the last field of
  `FooterItem` and `FooterSegment`, copied in `publish._with_footer`. Every footer label is
  one `QLabel` subclass that emits `clicked(action_id)` only when its item has an action;
  `FooterBar.action_clicked` → `HubMainWindow.run_action`.
- New footer segment `footer/repo_alerts.py` (left zone, order 33, action
  `security_alerts_dialog`), legend "Footer" section in `ui/legend.py`.
- New global action `actions/security_alerts.py` (`security_alerts_dialog`, after
  `EXTRA_LABELS_DIALOG`): builds the dialog payload from the snapshot's fact — no GitHub
  call. Table rows are built by a **pure, Qt-free function** (`not readable` rows,
  `+N more` rows with the Security-tab link, per-repo `checked HH:MM`).
- New `ui/security_alerts_dialog.py`: thin Qt view — sortable `QTableWidget`, one filter
  field (`setRowHidden`), severity item with rank-based `__lt__`, double-click opens
  `_URL_ROLE`, `follow_zoom`, one module-level `_DIALOG` reused. Refresh button →
  `engine.refresh("repo_alerts", full=True)`; the future's callback hops to the UI thread
  through a **queued signal on the dialog** (same mechanism as `BuildTimelineDialog`,
  equivalent to `bridge.invoke`; UI handlers get no bridge), then re-runs the action via
  `run_action`, which reuses the open dialog.

### Coordinator
- New `workflows/coordinator/repo_alerts.py`: `log_repo_alerts(repo_identifier, manager,
  *, force, enabled)`. Reads through the shared cache with the repo's existing
  `issue_manager`; one rule: signature changed → WARNING when alerts are open, else INFO;
  unchanged → nothing. Rate limits re-raised, other errors INFO. Last signature per
  `owner/repo` in `<app data>/coordinator_repo_alerts.json` (writes serialized by the
  dispatch lock).
- Flag `check_repo_alerts: bool = False` passed `run_dispatch_cycle` → `_run_cycle` →
  `_collect_work` → helper (`enabled=`), so neither `_collect_work` nor `_run_cycle` gains a
  branch. Only the CLI coordinator passes `True`; the hub's Launch bot keeps the default.

## KISS decisions
- Source state lives in the source (`_entries`), not read back from the snapshot.
- First read that completes (even with one repo's non-rate-limit error) counts as done;
  only a raised rate limit leaves the source unread.
- Single dialog instance (`_DIALOG`), not a keyed registry.
- `_count_flag` reused with a composed `source` string for the combined comment count.
- Signature = per kind `(count, truncated, severity_counts, readable)`, JSON text.

## Files

### Created
- `src/mcp_coder/workflows/pr_health/repo_alerts.py`
- `src/mcp_coder/workflows/coordinator/repo_alerts.py`
- `src/mcp_coder/hub/core/sources/repo_alerts.py`
- `src/mcp_coder/hub/core/footer/repo_alerts.py`
- `src/mcp_coder/hub/core/actions/security_alerts.py`
- `src/mcp_coder/hub/ui/security_alerts_dialog.py`
- `tests/workflows/pr_health/test_review_comments_commented.py`
- `tests/workflows/pr_health/test_repo_alerts.py`
- `tests/workflows/coordinator/test_repo_alerts.py`
- `tests/hub/core/assess/test_pr_cell_comment_reviews.py`
- `tests/hub/core/sources/test_repo_alerts.py`
- `tests/hub/core/footer/test_repo_alerts.py`
- `tests/hub/core/actions/test_security_alerts.py`
- `tests/hub/ui/test_security_alerts_dialog.py`

### Modified
- `src/mcp_coder/mcp_workspace_github.py`
- `src/mcp_coder/workflows/pr_health/assess.py`
- `src/mcp_coder/workflows/coordinator/cycle.py`
- `src/mcp_coder/cli/commands/coordinator/commands.py`
- `src/mcp_coder/hub/core/assess/pr_cell.py`
- `src/mcp_coder/hub/core/sources/__init__.py`
- `src/mcp_coder/hub/core/publish.py`
- `src/mcp_coder/hub/core/model.py`
- `src/mcp_coder/hub/core/footer/base.py`, `footer/__init__.py`
- `src/mcp_coder/hub/core/actions/__init__.py`
- `src/mcp_coder/hub/core/ui_registry.py`
- `src/mcp_coder/hub/ui/footer.py`, `ui/main_window.py`, `ui/legend.py`,
  `ui/extensions/__init__.py`
- Tests: `tests/hub/core/test_app.py`, `tests/hub/core/footer/test_basic.py`,
  `tests/hub/core/test_ui_registry.py`, `tests/hub/ui/test_footer.py`,
  `tests/hub/ui/test_legend.py`, `tests/cli/commands/coordinator/conftest.py`,
  `tests/workflows/coordinator/conftest.py`, `tests/workflows/coordinator/test_cycle.py`,
  `tests/cli/commands/coordinator/test_commands.py`, plus feedback fixtures that still lack
  `commented_reviews` (most already have it).
- Docs: `.claude/skills/pr_comment_triage/SKILL.md`, `docs/coordinator-vscodeclaude.md`,
  `docs/hub/requirements.md`, `docs/hub/data-model.md`, `docs/hub/data-inventory/pr.md`,
  `docs/hub/data-inventory/repo.md`, `docs/hub/data-inventory/snapshot-footer.md`,
  `docs/repository-setup/github.md`.

## Steps
1. "Comment" reviews in `_check_review_comments` (+ skill / coordinator docs).
2. PR cell: combined comment count.
3. Shim exports + shared `summarize()`.
4. Coordinator helper, state file and flag plumbing.
5. Hub `repo_alerts` source.
6. Footer click plumbing (generic).
7. Global action `security_alerts_dialog` + pure dialog rows.
8. Footer segment + legend Footer section.
9. Security alerts dialog, View menu entry, UI handler.
