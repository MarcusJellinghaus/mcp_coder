# review-implementation review log 1

## Round 1 — 2026-12-06

**Findings**:

src/mcp_coder/hub/core/publish.py:144 — medium — `_repo_states` builds a `RepoState` for every registry repo, including repos with Show off. `issue_cache` pauses those repos, so their `last_fetched` stops moving: after 3 intervals they count as `stale=True`, and any old `repo_errors` stay. `footer/basic.py:37-45` then turns `last_fetch` yellow (or red) for good and puts the hidden repo's old time in the "Last fetch" summary. Fix: skip hidden repos, or mark them paused / not stale (D-28: Show off = paused). Add a test with one repo set to Show off.
src/mcp_coder/hub/core/warn_once.py:15 — low — The filter goes on the `cycle` and `issues` loggers too. Those run on the 3-min `issue_cache` path and are shared with F1's launch cycle, not only the 10 s `sessions` path. `_seen` is never cleared, so a warning such as "Failed to build cache for X" is logged once per hub lifetime, even after the repo recovers and fails again later. Fix: limit the filter to the sessions-path loggers, or reset `_seen` / expire its entries.

**Decisions**:

tasks

- In src/mcp_coder/hub/core/publish.py `_repo_states` (~line 144), stop hidden (Show off) repos from affecting the footer: either leave them out of the published RepoState list, or mark them paused / not stale and ignore their old repo_errors (D-28: Show off = paused). footer/basic.py must then not turn `last_fetch` yellow or red because of a hidden repo, and must not use a hidden repo's last_fetched time in the 'Last fetch' summary. Add a test with one repo set to Show off and a last_fetched older than 3 intervals. It must check that the footer `last_fetch` stays non-stale and that the summary ignores the hidden repo's time.
- In src/mcp_coder/hub/core/warn_once.py (~line 15), keep warnings from the issue_cache path from being silenced for the hub's whole lifetime. Either attach the warn-once filter only to the 10 s sessions-path loggers and remove it from the `cycle` and `issues` loggers, or let `_seen` entries expire or reset (e.g. clear a key once that repo succeeds). Add a test: a warning such as 'Failed to build cache for X' is logged again after the repo recovers and then fails again.

**Changes**:

applied
applied
applied
