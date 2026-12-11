# review-plan review log 1

## Round 1 — 2026-12-11

**Findings**:

pr_info/steps/step_3.md:37 — high — `selected_by` (including `local_favourites`) is computed in `pr_health`, but `engine.set_local_favourite` writes with `notify=False` and only re-publishes, so `pr_health` is not re-run. After Add/Remove favourite on a PR row, the old state stays for up to one `pr_health` interval (~2 min): no ★, the row is not lifted into Favourites, Add is still offered and Remove is not. A favourite-only PR row (mode None) also stays visible after Remove. Fix: in `pr_health`, keep favourites only as candidates, and have `pr_rows.build_pr_rows` add or strip `LOCAL_FAVOURITES` from the current `ctx.settings` at publish time, dropping a row that is left with no selector.
pr_info/steps/step_6.md:40 — high — Same root cause as the step 3 finding. `_applies_add` / `_applies_remove` read `row.selected_by`, which stays stale until the next `pr_health` poll. The step has no test that toggling a PR favourite and re-publishing changes the row's ★ and the Add/Remove actions offered.
pr_info/steps/step_4.md:43 — medium — The RowView field list never sets `next_action` (nor `attention` / `attention_reasons`) from `pr_next_action` and the attention rules. Only `priority` uses the rank. The tests (line 86) only exercise `pr_next_action`, not the built row's `next_action` text. Add the field mapping and a test on `build_pr_rows(...)[i].next_action`.
pr_info/steps/step_5.md:33 — low — Step 5 shows PR rows in the snapshot before step 6 makes `open_issue` / `refresh_issue` / `history` / the Status double-click skip them. In between, the Status double-click on a PR row runs `refresh_issue`, which raises "#N is a pull request". Step 6 needs only `RowView.kind` (step 4) and `OPEN_PRS` (step 3), so it can come before step 5.
pr_info/steps/step_6.md:74 — low — The prune tests for `rows/favourites.prune_local_favourites` go into `tests/hub/core/actions/test_pr_row_actions.py`. Test structure should mirror the source, so they belong in `tests/hub/core/rows/test_favourites.py`.

**Decisions**:

tasks

- Fix stale favourites on PR rows (pr_info/steps/step_3.md:37). In step 3, `pr_health` should only collect local favourites as candidate PRs. `pr_rows.build_pr_rows` (step 4/5) should add or strip `LOCAL_FAVOURITES` in `selected_by` from the current `ctx.settings` each time it publishes, and drop any PR row that has no selector left. Then Add/Remove favourite takes effect on the next re-publish without waiting for `pr_health`. Update the step's described behaviour and tests to match.
- Add a test to pr_info/steps/step_6.md: toggle a local favourite on a PR row via `engine.set_local_favourite`, then re-publish, then assert the row's ★, its Favourites placement and the Add/Remove actions (`_applies_add` / `_applies_remove`) change straight away. Also assert that a favourite-only PR row (mode None) disappears after Remove.
- In pr_info/steps/step_4.md, add `next_action` (from `pr_next_action`) and `attention` / `attention_reasons` (from the attention rules) to the RowView field mapping in `build_pr_rows`. Add a test that checks `build_pr_rows(...)[i].next_action`, not only `pr_next_action` on its own.
- Put the step 6 work (open_issue / refresh_issue / history / Status double-click skipping PR rows) before step 5 shows PR rows in the snapshot, so no intermediate step lets a Status double-click on a PR row call `refresh_issue`. Renumber or reorder the step files and their cross-references to match.
- In pr_info/steps/step_6.md, put the tests for `rows/favourites.prune_local_favourites` in `tests/hub/core/rows/test_favourites.py`, matching the source layout, not in `tests/hub/core/actions/test_pr_row_actions.py`.

**Changes**:

applied
applied
applied
applied
applied
applied

## Round 2 — 2026-12-11

**Findings**:

`pr_info/steps/step_3.md:18` — high — Step 3 makes `sources/pr_health.py` import `rows.favourites` (`local_favourite_keys`), which creates an import cycle that depends on import order. Importing `rows.favourites` first runs `rows/__init__.py`. That loads `rows.merged`, then `assess.next_action`, then `assess/__init__.py`, then `assess.attention` and `assess.pr_cell`. Both of those run `from ..sources.pr_health import PR` at module level. If `sources.pr_health` is imported first (as `tests/hub/core/sources/test_pr_health.py:15` does; no `sources/*` module loads `assess` or `rows` beforehand), `PR` is not yet defined and the import fails with "partially initialized module". This is from reading the import statements; I did not run it. Fix: move `LOCAL_FAVOURITES_KEY`, `parse_stored`, `clean_local_favourites` and `local_favourite_keys` into a new dependency-free module, imported by `rows.favourites`, `sources.pr_health` and `pr_rows`. Correct the cycle note at `step_5.md:45` to match.
`pr_info/steps/step_2.md:51` — low — The engine behaviour tests (a `prs.unlinked` change refreshes `pr_health`; other paths don't) go into `tests/hub/core/sources/test_pr_health_settings.py`. The tests should mirror the source layout, so they belong in an engine test file, e.g. next to `tests/hub/core/test_engine_local_favourites.py`. Only the `unlinked_mode` tests belong in the `sources` test file.

**Decisions**:

tasks

- Fix the import cycle planned in pr_info/steps/step_3.md:18. Move `LOCAL_FAVOURITES_KEY`, `parse_stored`, `clean_local_favourites` and `local_favourite_keys` into a new module with no hub dependencies, so it imports neither `rows`, `assess` nor `sources`. Have `rows.favourites`, `sources.pr_health` and `pr_rows` import them from there, so `sources.pr_health` never imports the `rows` package. Update step 3's file list and tests to match, and correct the cycle note at pr_info/steps/step_5.md:45.
- In pr_info/steps/step_2.md:51, move the engine behaviour tests (a `prs.unlinked` change refreshes `pr_health`; other settings paths don't) out of `tests/hub/core/sources/test_pr_health_settings.py` into an engine test file next to `tests/hub/core/test_engine_local_favourites.py`. Keep only the `unlinked_mode` tests in the `sources` test file.

**Changes**:

applied
applied
applied

## Round 3 — 2026-12-11

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
