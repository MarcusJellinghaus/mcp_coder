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

## Round 2 — 2026-12-13

**Findings**:

`src/mcp_coder/hub/core/assess/next_action.py:163` — low — `_waiting_why` returns "no open PR" whenever the PR cell is missing. That includes a status-10 row that `pr_health` has not assessed yet (no `PR` fact at startup) and a parent issue, which `pr_health` never assesses. In those cases the why-line claims there is no PR without having checked. The test pins this as the "no PR fact" case in `tests/hub/core/assess/test_next_action_status.py`. Distinguish "PR not checked yet" from a checked no-PR result.

`src/mcp_coder/hub/core/actions/hand_to_bot.py:212` — low — A caught `GitHubRateLimitError` is reported as `hand to bot failed: <exc>` instead of going through `action_error(exc)` (`engine_actions.py`). The status bar then loses the "GitHub rate limit, resets at HH:MM UTC" text that merge and other actions show.

**Decisions**:

tasks

- In src/mcp_coder/hub/core/assess/next_action.py (_waiting_why, ~line 163): stop returning "no open PR" when the PR cell is missing. Return "no open PR" only for a checked no-PR result from pr_health. When no PR fact exists yet (a status-10 row before pr_health has assessed it, or a parent issue that pr_health never assesses), return a neutral why-line such as "PR not checked yet" instead. Update tests/hub/core/assess/test_next_action_status.py: the "no PR fact" case expects the new text, and add a case for the checked no-PR result.
- In src/mcp_coder/hub/core/actions/hand_to_bot.py (~line 212): report a caught GitHubRateLimitError through action_error(exc) from engine_actions.py, as merge and the other actions do, instead of the generic 'hand to bot failed: <exc>' text, so the status bar shows the rate-limit reset time. Add a test that asserts the rate-limit message.

**Changes**:

applied
applied
applied

## Round 3 — 2026-12-13

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
