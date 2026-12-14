# Step 5 — Dialog docstrings and docs

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_5.md`).
> Steps 1–4 are done. Implement step 5 only: docstrings and documentation, no logic
> change. Make all checks pass. One commit.

## WHERE

- `src/mcp_coder/hub/ui/history_dialog.py`
- `docs/hub/requirements.md` (R-52)
- `docs/hub/data-model.md` (§4.13)
- `docs/hub/data-inventory/issue.md`

## WHAT / HOW

- `history_dialog.py`:
  - module docstring: the tree also holds comments (children of their build or
    period, else top level); double-clicking a build opens its console, a comment
    opens it on GitHub.
  - `_item` docstring: the row's URL (build console or comment) goes into `UserRole`.
  - `_open_item` docstring: opens the double-clicked row's URL (build console or comment).
- R-52 (`requirements.md`), append:
  - every comment is a row (author, first line, double-click opens it on GitHub,
    tooltip the first 10 lines);
  - trusted workflow failure / hand-off / crash comments read
    `❌ <title> <kind>: <Error, else Reason>`, role bot, and sit under their build when
    it is loaded, else under the period containing their time, else at top level;
  - Copy as text withholds untrusted bodies (`[untrusted @login] body withheld`);
  - comments are fetched with the events when the dialog opens and fail on their own.
- §4.13 (`data-model.md`):
  - `build_timeline(changes, builds, now, *, comments=())`;
  - `TimelineRow` gains `CommentEntry(at, author, body, url, trusted, failure)`;
    `BuildEntry.comments`, `Period.comments`; `IssueTimeline.comments_error`;
  - rules: trust from `is_trusted_author` + `get_trusted_commenters` once per load;
    parsing only for trusted authors (`parse_failure_comment`,
    `workflow_utils/failure_handling.py`); build match by `(job_path, number)` from the
    Build URL, winning over time; period `[start, start + duration)`, current period
    open-ended; otherwise top level; no `created_at` → last; a rate limit on events
    skips comments.
- `docs/hub/data-inventory/issue.md`: add one row in the existing 14-column format for
  `issue_timeline_github` (History's GitHub part): events (`get_issue_events`, labeled /
  unlabeled / closed / reopened) and comments (`get_comments`) of one issue;
  produced by `load_timeline` (`services/issue_timeline/load.py`); used by the hub
  History dialog; not stored; cost: 1 events request + 1 issue GET + 1 comments page
  per 30 comments, when the dialog opens; skipped while paused; comments skipped after
  a rate limit on events; `get_comments` returns `[]` for swallowed errors; status
  "exists as-is"; relevance "useful". Update the summary line's row and status counts
  (22 → 23 rows, exists as-is 15 → 16).
