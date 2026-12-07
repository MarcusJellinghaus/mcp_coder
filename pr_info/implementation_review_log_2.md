# review-implementation review log 2

## Round 1 — 2026-12-07

**Findings**:

`src/mcp_coder/hub/core/cycles/launch_log.py:56` — low — After a rate-limited run, `LaunchLog.emit` replaces `_last_skipped` with only the outcomes recorded before the raise. The launch phase's capacity skip never gets recorded on such a run, so the next good cycle logs that unchanged skip again. This breaks "skipped only when changed vs. the previous cycle". Fix: on a partial run, merge the new keys into the memory instead of replacing it.
`src/mcp_coder/hub/core/assess/interactive_session.py:103` — low — When no slot is free (`free <= 0`), an eligible `create` row gets no why-line at all. G2's capacity skip is repo-level (`issue=None`), so it never becomes a row fact either. The row says nothing at full capacity, even though the partial-capacity case gets the "queued: …" line.
`src/mcp_coder/hub/core/footer/sessions.py:49` — low — The tooltip labels the last cycle run "rate-limited" whenever `snapshot.paused_until` is set, even if a source caused the pause and the launch cycle itself finished fine. The label should come from the cycle's own result, not the global pause.

**Decisions**:

tasks

- In src/mcp_coder/hub/core/cycles/launch_log.py (~line 56), change LaunchLog.emit so that on a partial (rate-limited) run it merges the newly recorded skip keys into _last_skipped instead of replacing it, so skips not reached before the raise (e.g. the launch phase's capacity skip) are not re-logged on the next good cycle; add a test covering rate-limited run followed by a normal cycle with an unchanged capacity skip.
- In src/mcp_coder/hub/core/assess/interactive_session.py (~line 103), give eligible `create` rows a why-line when no slot is free (free <= 0), consistent with the existing "queued: …" line for the partial-capacity case; add a test for the full-capacity case.
- In src/mcp_coder/hub/core/footer/sessions.py (~line 49), derive the "rate-limited" label for the last launch cycle run from that cycle's own result rather than from snapshot.paused_until, so a pause caused by another source does not mislabel a successful launch cycle; add a test where paused_until is set but the launch cycle finished normally.

**Changes**:

rebase-needed

**Escalate reason**: rebase
