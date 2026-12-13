# review-plan review log 1

## Round 1 — 2026-12-13

**Findings**:

pr_info/steps/step_3.md:14 — high — Step 3 does not update `tests/hub/core/test_publish_pr_rows.py:181` (`test_favourite_only_pr_row_hidden_with_show_favourites_off`). That test expects a PR row picked only by the local-favourite selector to be dropped when the switch is off, which is exactly the `_passes` branch this step removes. It will fail after step 3. Add it to WHERE and "Tests first", and rewrite it so `PR_A7` stays in the PR group (`_children(snapshot, PR_GROUP_KEY) == [PR_A7, PR_A8]` and no `FAVOURITES_KEY` group). This also covers the acceptance criterion that PR rows are not dropped.
pr_info/steps/step_4.md:16 — high — Step 4 does not update `tests/hub/ui/test_window_chrome.py:458` (`test_snapshot_sets_launch_tooltips_only`). It loops over `("show_bot", "show_human", "show_unassigned", "show_favourites")` and reads `actions[toggle_id]`, which raises `KeyError` once `show_favourites` leaves `TOOLBAR_TOGGLES`. Add it to "Tests first" and drop `"show_favourites"` from that tuple.
pr_info/steps/step_2.md:75 — medium — Step 2 does not update `tests/hub/core/actions/test_refresh_issue.py:262`. It asserts the row-menu labels `["Open issue", "Refresh issue", "Add to favourites", "History"]`, and step 2 renames that label to `"Star"`, so the test breaks within step 2. Add the file to "Tests first" and to the summary's file list.

**Decisions**:

tasks

- In pr_info/steps/step_3.md, add tests/hub/core/test_publish_pr_rows.py to WHERE and 'Tests first': rewrite test_favourite_only_pr_row_hidden_with_show_favourites_off (line ~181) so that a PR row picked only by the local-favourite selector (PR_A7) stays in the PR group: assert _children(snapshot, PR_GROUP_KEY) == [PR_A7, PR_A8] and that no FAVOURITES_KEY group exists. Rename the test to match the new behaviour.
- In pr_info/steps/step_4.md, add tests/hub/ui/test_window_chrome.py to 'Tests first': in test_snapshot_sets_launch_tooltips_only (line ~458), remove "show_favourites" from the toggle_id tuple, because the toggle leaves TOOLBAR_TOGGLES.
- In pr_info/steps/step_2.md, add tests/hub/core/actions/test_refresh_issue.py to 'Tests first' and to the summary's file list: update the expected row-menu labels at line ~262 so 'Add to favourites' becomes 'Star'.

**Changes**:

applied
applied
applied
applied

## Round 2 — 2026-12-13

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
