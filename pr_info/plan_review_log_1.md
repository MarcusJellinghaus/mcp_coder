# review-plan review log 1

## Round 1 — 2026-12-07

**Findings**:

`pr_info/steps/summary.md:9` — medium — The "Decisions from plan review (binding)" go further than the issue allows: they add `LinkIndex.headers` and `LinkIndex.open_blockers`, and make `next_in_epic` exclude label-held issues. The issue says any H1a/H1b edit beyond its list means "stop and report", and neither the issue body nor its comments record these decisions. Implementers and reviewers working from #1576 will hit a contradiction. Record the decisions on the issue, or amend its "Edits to H1a / H1b code" list.
`pr_info/steps/step_9.md:6` — medium — Steps 2, 3, 5, 7 and 8 change what `tests/hub/ui/test_scale.py` (10,000 rows, 1 s bounds) runs: `LINK_INDEX_BUILDERS` and `CONTRIBUTORS`. Step 9 adds `GROUPER`. That module is only run from step 9 on, and only with `-n auto`, which skips the timing asserts. A bound breach would first show in CI's serial run. Step 9 (and step 10) should also run `tests/hub/ui/test_scale.py` with `-n 0`, as CI does.
`pr_info/steps/step_2.md:68` — low — Only open cached issues count as children found via `parent`. The issue defines progress over "the cached children whose `parent` points to it". A closed cached child that is not yet in the parent's lagging `sub_issues` refs drops out of both done and total. Count closed cached children in `progress` only (still never as nodes or edges), or note the deviation as accepted.
`pr_info/steps/step_11.md:34` — low — The §4.9 doc fixes don't touch the `external_refs` row ("refs into unconfigured or unshown repos", header tooltip, R-21). They also don't touch its "superset of `next_in_epic`" wording, which step 3's "subset, except children that are parents" contradicts. Neither step builds an external-refs tooltip. Drop or adjust those rows so the doc matches the code.

**Decisions**:

tasks

- In pr_info/steps/step_9.md (around line 6) and pr_info/steps/step_10.md, add an explicit serial run of tests/hub/ui/test_scale.py with `-n 0` (as CI does), so the timing bounds are checked after the LINK_INDEX_BUILDERS, CONTRIBUTORS and GROUPER changes.
- In pr_info/steps/step_2.md (around line 68), change the progress computation so that closed cached children whose `parent` points to the epic count toward progress done/total, even when the parent's `sub_issues` refs do not list them yet. They must still never become nodes or edges. Add a test for a closed cached child that is missing from the parent's sub_issues refs.
- In pr_info/steps/step_11.md (around line 34), extend the §4.9 doc fixes to cover the `external_refs` row. Drop or adjust the header-tooltip/R-21 text about 'refs into unconfigured or unshown repos', since no step builds that tooltip. Replace the 'superset of `next_in_epic`' wording with the step 3 semantics: 'subset, except children that are parents'.

**Changes**:

applied
applied
applied
applied

## Round 2 — 2026-12-07

**Findings**:

`pr_info/steps/step_5.md:14` — medium — When `blocked_by_open` is None, the hold contributor adds a "dependencies unknown" why-line, on context rows too. `make_issue` fixtures leave that field out, so the exact-why asserts in `tests/hub/core/assess/test_next_action.py` (lines 174 and 219 `row.why == ()`, line 232 full list) break once the hold contributor joins the real `CONTRIBUTORS`. Step 5 lists only the `test_contributor_spec` pin. Either add those asserts to step 5's test updates, or give `make_issue` a default of `blocked_by_open: 0`.
`pr_info/steps/step_2.md:69` — low — `is_parent` and `epics` count only open cached children found via `parent`. The issue's epic definition is "parent of a cached child", of any state. Progress (line 64) is computed only for `is_parent`. So an open parent whose only link evidence is a closed cached child (its `sub_issues` refs and `sub_issues_total` still lagging) is not an epic, and the closed-child progress added in round 1 never shows.
`pr_info/steps/step_11.md:12` — low — `docs/hub/data-inventory/row-view.md` is not in the doc list. Its `next_to_pick` row still says "not an epic header" and "superset of `next_in_epic`", which contradicts step 3 (reads `is_parent`; `next_in_epic` is a subset except children that are parents).

**Decisions**:

tasks

- In pr_info/steps/step_5.md (around line 14), fix the test breakage caused by the hold contributor's 'dependencies unknown' why-line once it joins CONTRIBUTORS. Preferred fix: give the `make_issue` test fixture a default of `blocked_by_open: 0` and list that fixture change in step 5's test updates. Otherwise, list the exact-why asserts in tests/hub/core/assess/test_next_action.py (lines ~174, ~219 and ~232) as asserts step 5 must update.
- In pr_info/steps/step_2.md (around line 69), make `is_parent` and `epics` count cached children of any state found via `parent`, not only open ones. That way an open parent whose only link evidence is a closed cached child becomes an epic and shows closed-child progress. Closed children still never become nodes or edges. Add a test for this case.
- In pr_info/steps/step_11.md (around line 12), add docs/hub/data-inventory/row-view.md to the doc list. Update its `next_to_pick` row to match step 3: it reads `is_parent` instead of 'not an epic header', and `next_in_epic` is a subset of it except children that are parents, replacing the 'superset of `next_in_epic`' wording.

**Changes**:

applied
applied
applied
applied

## Round 3 — 2026-12-07

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
