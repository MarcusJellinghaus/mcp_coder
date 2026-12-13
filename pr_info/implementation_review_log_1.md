# review-implementation review log 1

## Round 1 — 2026-12-13

**Findings**:

`src/mcp_coder/hub/core/assess/pr_cell.py:121` — low — The tooltip text `_NEWER` ("trusted, newer than the last review round") for `changes requested` / `comments` is wrong whenever there is no watermark. `_check_review_comments` then counts every standing changes-requested review: on every PR row without an issue, and on issue rows with no review-label events. The tooltip should only claim "newer than the last review round" when a watermark actually filtered the items.
`src/mcp_coder/hub/core/pr_rows.py:103` — low — On PR rows, `PrCell.draft` comes from `data.draft` (the PR list, fresh every poll), but the `draft` flag comes from `health.draft`. That health is reused from memory while a non-final PR is not due, for up to `RECHECK`. So the cell can briefly show `draft=True` without the `draft` flag, or the reverse. Taking `draft` from `data.draft` in the flag path too, or overriding `health.draft` with `data.draft`, keeps the two in step.

**Decisions**:

tasks

- In src/mcp_coder/hub/core/assess/pr_cell.py (~line 121), show the `_NEWER` tooltip text ("trusted, newer than the last review round") for `changes requested` / `comments` only when a review watermark actually filtered the items. When there is no watermark (PR rows without an issue, or issue rows with no review-label events), use wording that does not claim the items are newer than a review round. Add tests for both the watermark case and the no-watermark case.
- In src/mcp_coder/hub/core/pr_rows.py (~line 103), make the `draft` flag on PR rows use the same source as `PrCell.draft`, which is `data.draft` from the PR list fetched each poll. Either override `health.draft` with `data.draft` before building the flags, or read `data.draft` directly in the flag path, so the cell and the flag cannot disagree while cached health is reused. Add a test where the cached health and the fresh PR data disagree on draft.

**Changes**:

applied
applied
applied

## Round 2 — 2026-12-13

**Findings**:

`docs/hub/data-inventory/repo.md:24` — low — The `auto_merge` row still lists "auto-merge pending" (R-41, F3) as a hub display, but this branch removes the auto-merge flag from R-41, and `pr.md` now says "not shown: no hub flag". Update the display column to match.

**Decisions**:

tasks

- In docs/hub/data-inventory/repo.md (~line 24), update the display column of the `auto_merge` row. It still lists "auto-merge pending" (R-41, F3), but this branch removed that flag from R-41. Make it match pr.md, which says "not shown: no hub flag".

**Changes**:

applied
applied

## Round 3 — 2026-12-13

**Findings**:

NO FINDINGS

The relevant unit tests pass: 3237 in `tests/hub/core` and `tests/workflows/pr_health`. I did not run mypy, ruff or the full unit suite.

**Decisions**:

dismiss

**Changes**:

dismiss
