# review-plan review log 1

## Round 1 — 2026-12-14

**Findings**:

`pr_info/steps/step_2.md:38` — high — Step 2 adds `CommentEntry` to `TimelineRow` but only edits `timeline.py` (WHERE, lines 11–12). In `render.py:147`, `row_cells` treats every row that isn't a `Period` or `StateChange` as a build (`build = row.build`). The row type there becomes `BuildEntry | CommentEntry`, so mypy fails on `CommentEntry` having no `.build`, and step 2's checks can't pass. Fix: give step 2 a minimal `CommentEntry` branch in `render.row_cells` (or a narrowing guard), or move the `TimelineRow` union change into step 3.
`pr_info/steps/step_5.md:49` — low — The new `issue.md` row is marked "useful", but the plan only updates the summary line's row and status counts. The Relevance count (`6 useful` → `7`) is left stale.

**Decisions**:

tasks

- Update pr_info/steps/step_2.md so step 2's checks can pass after `CommentEntry` joins the `TimelineRow` union. Add `render.py` to the step's WHERE section and give `row_cells` (render.py:147) a minimal `CommentEntry` branch or narrowing guard before it reads `row.build`. That way mypy does not fail on `CommentEntry` lacking `.build`. If that doesn't fit, move the `TimelineRow` union change into step 3, where the rendering is added.

**Changes**:

applied
applied
