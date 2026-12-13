# review-implementation review log 1

## Round 1 — 2026-12-13

**Findings**:

`src/mcp_coder/hub/core/sources/pr_health.py:707` — medium — `_unknown_wake` also counts `_pr_memory` entries that `_previous_rows` keeps when the PR-list fetch or cache setup fails. Those entries are not re-assessed, so their `next_due` stays in the past with streak 1–3. The wake then stays in the past, and `pr_health` (GitHub cost) runs every `DEBOUNCE` (15 s) for as long as the failure lasts. The retry cap never applies because the streak cannot advance. Fix: only count entries with `next_due >= now` of this poll, or reset `unknown_streak` on rows served by `_previous_rows`. Add a test for a failed list after an `unknown` PR row.

`src/mcp_coder/hub/core/actions/hand_to_bot.py:101` — low — `_label_name` repeats `merge._label_names` (`src/mcp_coder/hub/core/actions/merge.py:139`): both run the same `build_label_lookups(load_labels_config(get_labels_config_path()))["id_to_name"]` lookup. Share one helper.

**Decisions**:

tasks

- In src/mcp_coder/hub/core/sources/pr_health.py (_unknown_wake, ~line 707): stop counting _pr_memory entries carried over by _previous_rows when the PR-list fetch or cache setup fails. Either count only entries whose next_due >= now of the current poll, or reset unknown_streak on rows served from _previous_rows. A past-due wake must not keep pr_health polling every DEBOUNCE during the failure. Add a test: an 'unknown' mergeable PR row, then a failed PR-list fetch on the next poll; assert the wake is not in the past (or is None) and pr_health is not rescheduled every DEBOUNCE.
- Remove the duplicated label-id-to-name lookup: src/mcp_coder/hub/core/actions/hand_to_bot.py:101 (_label_name) and src/mcp_coder/hub/core/actions/merge.py:139 (_label_names) both run build_label_lookups(load_labels_config(get_labels_config_path()))["id_to_name"]. Extract one shared helper in the actions package, have both modules use it, and update the tests that patch either function.

**Changes**:

applied
applied
applied
