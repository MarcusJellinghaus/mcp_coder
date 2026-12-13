# Step 9 — Docs

Change 9 of the issue. See `pr_info/steps/summary.md` for what steps 1–8
changed.

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_9.md`).
> Implement only this step: update the hub docs listed below so they match
> the code of steps 1–8. Read the code first; don't describe anything the
> code doesn't do. Docs only; commit once.

## WHERE / WHAT

`docs/hub/data-inventory/pr.md`
- Summary bullets: drop `AlertsResult.skipped` and the CI run `url` from the
  "Closed (not needed)" line; note they are now carried.
- Table rows: `ci_run_url` (now in `PrHealth.ci_run_url` → PR tooltip
  `CI run:` line and "Open CI run"), `alerts_skipped` (`PrHealth.alerts_skipped`
  → tooltip "alerts not checked"), `trusted_feedback` (three flags
  `unresolved threads` / `changes requested` / `comments`, counts in the
  tooltip via `trusted_threads` / `trusted_changes_requested` /
  `trusted_comments`), `assessed_at` (implemented as the source's
  "unchanged since" time → `RowMemory.pr_unchanged_since` → tooltip line),
  `pr.draft` (`draft` flag on issue rows and PR rows), `auto_merge_pending`
  (no hub flag; the config-derived auto-merge flag is gone), `mergeable_state`
  (`behind base`, `blocked`, `unstable`, `mergeability pending` flags and
  their gates).
- "PR rows" section: the `draft` bullet (both row kinds now); scope sentence
  "a selected issue" = a displayed issue row; cost note: every displayed open
  issue of the shown repos is assessed (All view: every open issue).

`docs/hub/data-inventory/hub-memory-and-settings.md`
- Add `RowMemory.pr_unchanged_since` next to `RowMemory.last_pr_number`.

`docs/hub/data-model.md`
- §4.1 `auto_merge`: "Shown as" → repo dialog read-only only.
- RowMemory table (around `last_pr_number`): add `pr_unchanged_since`.
- §4.6: the source assesses every *displayed* open issue (issue rows of
  `scope_rows`, any selector, context rows included; parents skipped);
  payload list gains the five new `PrHealth` fields; replace "No URL, no
  `assessed_at` …" with the `ci_run_url` field and the "unchanged since"
  memory; `PR_CELL` table gains `ci_run_url`, `notes`, and the flag list.
- §4.10 PR rows: drop "plus a `draft` flag on PR rows only"; attention
  (red for conflict / failing CI with reason `… — no issue, so no bot fixes
  it`, dark red untrusted, none for behind).

`docs/hub/requirements.md`
- R-41: the full flag set (CI passed, behind base, blocked, unstable,
  mergeability pending, draft, unresolved threads / changes requested /
  comments with counts in the tooltip); no auto-merge flag; every displayed
  PR, whatever selected the row.
- R-43: PR-row colours (red conflict / failing CI, dark red untrusted, no
  tint for behind) alongside the existing Next Action text.
- R-45 / R-47: colour rules include PR rows.
- R-46: red also covers PR rows without an issue, where no process covers the
  problem ("no issue, so no bot fixes it").
- R-50: add "open CI run" (rows with failing CI: `<PR>/checks`, branch-only
  rows: the run URL).

## HOW

Edit in place; keep each file's existing table format and line style. No
code changes.

## ALGORITHM / DATA

None.

## Tests

None (docs only).
