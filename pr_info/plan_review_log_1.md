# review-plan review log 1

## Round 1 — 2026-12-18

**Findings**:

pr_info/steps/step_4.md:33 — medium — The plan says the action makes "one GitHub request per open epic", but each `IssueManager.list_sub_issues` call makes at least two: `_fetch_issue` for the parent, then one `get_sub_issues` request per page (PyGithub returns 30 per page by default, so an epic with 100 sub-issues needs 4 pages). The repo lookup is cached. Give the request count correctly in the docstring.
pr_info/steps/step_8.md:37 — medium — The data-inventory "Requests" cell says "1 GitHub request per open epic". That understates the real cost: 1 issue fetch plus at least 1 sub-issue page per epic. Fix the same wording in summary.md:44 and in the R-53 bullet.
pr_info/steps/step_2.md:53 — medium — The catalogue fallback returns `""` for an issue without a status label. The issue's constraint says this fallback must match #1919's `—` "whichever lands second", and the plan never mentions that overlap. #1919 is still open, so add a note: if #1919 has landed, the fallback returns `—`, the same as `columns/basic.py`.
pr_info/steps/step_6.md:1 — medium — Step 6 bundles six separate features in one commit: `colour_role`/`COLOURS`, the critical-path outline, the Status cell with chip, title elision with tooltips, the legend rewrite, and the Show done checkbox. That works against "prefer several small steps". Split it, e.g. (a) state colours, critical outline and legend; (b) Status cell, glyphs, elision and tooltip; (c) Show done.
pr_info/steps/step_1.md:48 — low — A member that is not shown and has no `nest_group` parent is appended at depth 0 at the end. When the header row is placed, the main view puts such top-level members under the header at depth 1. So the depth of the same member changes depending on whether it is shown.
pr_info/steps/step_6.md:62 — low — The issue asks for "bold bar text" on critical-path items, but the plan makes the row label bold. Decide which one is meant (or both) and say whether the in-bar reason is bold too.

**Decisions**:

tasks

- pr_info/steps/step_4.md:33: correct the request-count wording for the action and its docstring. Each open epic costs one parent-issue fetch (`_fetch_issue`) plus one `get_sub_issues` request per page (30 per page by default, so 100 sub-issues means 4 pages). The repo lookup is cached.
- pr_info/steps/step_8.md:37 (data-inventory 'Requests' cell), summary.md:44 and the R-53 bullet: replace '1 GitHub request per open epic' with the same corrected count (1 issue fetch + at least 1 sub-issue page per epic).
- pr_info/steps/step_2.md:53: add a note on the overlap with #1919. The catalogue fallback for an issue with no status label must match #1919's fallback, whichever lands second. If #1919 has landed, it returns '—', the same as `columns/basic.py`.
- pr_info/steps/step_6.md: split step 6 into smaller steps, each with its own tests and commit: (a) `colour_role`/`COLOURS` state colours, critical-path outline and legend rewrite; (b) Status cell with chip, glyphs, title elision and tooltips; (c) the Show done checkbox. Renumber the later steps and update summary.md to match.
- pr_info/steps/step_1.md:48: make a member's depth the same whether or not it is shown. A member with no `nest_group` parent that is appended at the end must get the same depth the main view gives top-level members under the header row (depth 1 when the header row is placed). Add a test for that case.
- pr_info/steps/step_6.md:62: follow the issue's 'bold bar text' for critical-path items. Bold the text in the bar, including the in-bar reason. State whether the row label is also bolded, and update the tests to match.

**Changes**:

applied
applied
applied
applied
applied
applied
applied
