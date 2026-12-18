# Summary — #1920 PR column puts bad news first

Part of epic #1918. The PR column (200 px, elided on the right) currently
shows good news first (`#123 · CI passed, behind ba…`). This change orders the
flags by severity, puts counts in the cell text, tints PR rows without an
issue for every problem a human must fix, and lets conversation comments
count on PRs without an issue, with a local "handled" watermark.

## Goals (from the issue)

1. Flags ordered by severity, counts in the cell text, short words
   (`conflict`, `2 alerts`, `3 threads`, `1 comment`).
2. `CI passed` / `approved` hidden in the cell text while any other flag
   except `merged` is present.
3. Tooltip lists every flag with its count and source (as today).
4. Red on PR rows without an issue for conflict, CI failing, final alerts and
   trusted feedback; dark red for untrusted as today; `behind base` no tint.
5. PRs without an issue: trusted conversation comments count when newer than a
   local handled watermark (right-click **Mark comments handled**), never by
   the PR author or a `[bot]` login; untrusted comments stay ignored, as
   today. Threads and changes-requested reviews are not filtered by the
   watermark.
6. `blocked` / `unstable` shown whatever the CI state (not on drafts).
7. New `review requested` flag from the open-PR list's `requested_reviewers`.
8. CI tooltip describes the aggregate (`N CI runs on the head: …`).

## Architectural / design changes

- **`PrFlag` gets a display label.** `PrFlag(text, source, label="")`:
  `text` stays the stable filter value (today's names, e.g. `merge conflict`,
  `unresolved threads`), `label` is the counted short word for the cell text
  (`shown` property = `label or text`). Saved column filters and the word
  matches (`CI_FAILING` in `open_pr.py`, `"CI running"` in
  `next_action._waiting_why`) keep working because `text` is unchanged.
- **Order is built, not sorted.** `health_flags()` appends flags in the
  severity order of the issue; the label flags (`merge failed` / `merged`)
  are prepended in `PrCellContributor`. `CI passed`, `approved` come last.
- **Good-news suppression is a view concern.** New `shown_flags(flags)` in
  `pr_cell.py`, used only by the PR column's cell text. `PrCell.flags` keeps
  every flag, so the tooltip and filter values still list them all.
- **One watermark field.** `PrHealth.review_watermark` also carries the
  handled watermark of a PR without an issue: `assess_open_pr(handled_at=…)`
  seeds it. The tooltip wording picks "newer than marked handled" when
  `issue_number is None`, else "newer than the last review round". No new
  `handled_at` field.
- **Two new `PrHealth` fields** from data mcp-workspace already returns:
  `requested_reviewers` (open-PR list, issue rows and PR rows alike) and
  `ci_run_count` (`len(run["run_ids"])`).
- **Local storage.** `hub.json` key `prs.comments_handled`:
  `{"owner/repo#n" (casefolded): "<UTC ISO, seconds>"}`. Stored with
  `isoformat(timespec="seconds")`, the same form as GitHub's `created_at`, so
  `assess.py` keeps comparing timestamps as strings. Helpers live in
  `sources/open_prs.py` (pure, already the home of PR-row helpers). Pruned
  after a full publish like `favourites.local`: an entry goes when its repo's
  fetched open-PR list lacks the number.
- **Re-assessment on change.** `pr_health` serves a PR row's health from
  memory only while `health.review_watermark` equals the stored watermark
  (`watermark_changed` in `pr_health_rules.py`); the health itself records the
  watermark it was computed with, so no new `_PrEntry` field.
- **Action without an engine method.** `mark_comments_handled` is a row
  action with a no-op `run` (like Star); its UI handler writes the setting
  through `engine.settings` (already on `HubEngineLike`) and calls
  `engine.refresh("pr_health")`. No engine or protocol change.
- **PR-row colour** reuses the issue-row problem lists:
  `automated_problems(health) + review_problems(health)` (the latter made
  public in `attention.py`). Issue-row rules are unchanged; the coordinator is
  unchanged.

## Decisions taken in planning

- Changes requested shows as `N changes requested` (count prefix like the
  others, same noun for 1 and many).
- **Mark comments handled** applies to every PR row (`row.kind == "pr"`).
- With no watermark stored, every PR row without an issue that has trusted
  comments turns red until marked handled (issue's rollout decision).
- **Only trusted conversation comments count on PRs without an issue.**
  Untrusted conversation comments stay ignored there, as today: they never
  reach `untrusted_feedback`, so they add no `untrusted feedback` flag and no
  dark-red tint. Untrusted threads and changes-requested reviews keep going to
  `untrusted_feedback` as today.
- `pr_health.py` is at 749 lines: step 6 moves the pure `_since` helper into
  `pr_health_rules.py` to make room.

## Files

### Created
- `src/mcp_coder/hub/core/actions/comments_handled.py` — `MARK_COMMENTS_HANDLED` action
- `src/mcp_coder/hub/ui/comments_handled.py` — UI handler writing the watermark
- `tests/hub/core/assess/test_pr_cell_order.py`
- `tests/hub/core/sources/test_open_prs_comments_handled.py`
- `tests/hub/core/sources/test_pr_health_comments_handled.py`
- `tests/hub/core/test_publish_comments_handled.py`
- `tests/hub/core/actions/test_comments_handled.py`
- `tests/hub/ui/test_comments_handled.py`

### Modified
- `src/mcp_coder/workflows/pr_health/assess.py` (steps 1, 3, 4)
- `src/mcp_coder/hub/core/assess/pr_cell.py` (steps 1–4)
- `src/mcp_coder/hub/core/columns/pr.py` (step 2)
- `src/mcp_coder/hub/core/assess/attention.py`, `src/mcp_coder/hub/core/pr_rows.py` (step 5)
- `src/mcp_coder/hub/core/sources/open_prs.py`, `sources/pr_health.py`,
  `sources/pr_health_rules.py`, `hub/core/settings.py`,
  `hub/core/engine_publish.py` (step 6)
- `src/mcp_coder/hub/core/actions/__init__.py`,
  `src/mcp_coder/hub/ui/extensions/__init__.py` (step 7)
- `src/mcp_coder/hub/ui/legend.py`, `docs/hub/requirements.md`,
  `docs/hub/data-model.md`, `docs/hub/data-inventory/pr.md`,
  `docs/hub/data-inventory/hub-memory-and-settings.md`,
  `docs/hub/data-inventory/row-view.md` (step 8)
- Existing tests whose expectations change: `tests/workflows/pr_health/test_assess_open_pr.py`,
  `tests/hub/core/assess/test_pr_cell.py`, `tests/hub/core/assess/test_pr_cell_memory.py`,
  `tests/hub/core/columns/test_pr.py`, `tests/hub/core/columns/test_filter_values.py`,
  `tests/hub/ui/test_pr_column.py`, `tests/hub/core/test_pr_rows.py`,
  `tests/hub/core/assess/test_attention.py` and others the steps name.

## Steps

1. Comments on PRs without an issue count, filtered by the handled watermark (`assess.py`).
2. Severity order, counts, short words, good news only when nothing is bad (PR cell + column).
3. `blocked` / `unstable` whatever the CI state; CI tooltip describes the aggregate.
4. `review requested` flag.
5. Colour on PR rows without an issue.
6. Handled watermark in `hub.json`, read by `pr_health`, pruned after a full publish.
7. Right-click **Mark comments handled**.
8. Docs and Help → Legend example.
