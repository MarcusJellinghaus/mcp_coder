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

## Round 2 — 2026-12-18

**Findings**:

pr_info/steps/step_6.md:51 — medium — The in-bar reason, and the bold bar text that marks the critical path, will almost never be visible. A one-step bar is `0.8 × (horizontalAdvance("Step 00") + line)`, about 50 px at zoom 1.0. After padding, even "CI failing", "your turn" or "waiting for #N" won't fit, and no other surface shows the reason. Pick one fix: size `step_width` so a typical reason fits, or add `item.reason` to the row tooltip in step 7 (`step_7.md:36`) so the state reason can still be read.
pr_info/steps/step_3.md:31 — low — `ChartDialog.on_snapshot` gets `DONE_TITLES` only in step 7. Every action's finish publishes a snapshot, so from step 4 to step 6 the titles the action loaded are dropped by the very next recompute. Move that one-line `on_snapshot` change into step 4 (or step 3), with step 7's test 6.
pr_info/steps/step_2.md:72 — low — When a member has no row, `_row_state` reads the single status label's `StatusInfo` and attention even if the issue has an ignore_status label. `assess/status.py` skips the `status-*` labels in that case, so `_state`/`_row_state` can classify differently from the main view. Use `status=None` and label attention only when `catalogue.ignore_status_label(...)` is set, matching `_status_cell`.
pr_info/steps/step_10.md:37 — low — Step 10 doesn't touch two doc cells that `DONE_TITLES` makes wrong: "memory, never cached" in the `work-groups.md` dependency-chart row, and "never cached" in data-model §4.14 (`data-model.md:487`). Both should name the process-lifetime title map.

**Decisions**:

tasks

- pr_info/steps/step_7.md:36: add `item.reason` to the row tooltip, so the state reason can still be read when the in-bar text doesn't fit a one-step bar. Add a test that checks the tooltip contains the reason. In pr_info/steps/step_6.md:51, note that the in-bar reason is elided when it doesn't fit and that the tooltip is where the reason always appears.
- pr_info/steps/step_3.md:31 and pr_info/steps/step_7.md: move the one-line `ChartDialog.on_snapshot` change that passes `DONE_TITLES` from step 7 into step 4. Move step 7's test 6 with it, so the titles the action loads survive the next recompute from step 4 onward.
- pr_info/steps/step_2.md:72: in `_row_state`, for a member with no row, use `status=None` and label attention only when `catalogue.ignore_status_label(...)` is set. This matches `_status_cell` and `assess/status.py`. Add a test with an ignore_status-labelled issue that also carries a status label.
- pr_info/steps/step_10.md:37: add updates for two doc cells. In the `work-groups.md` dependency-chart row, change 'memory, never cached'; in data-model.md:487 (§4.14), change 'never cached'. Both must name the process-lifetime `DONE_TITLES` title map.

**Changes**:

applied
applied
applied
applied
applied

## Round 3 — 2026-12-18

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
