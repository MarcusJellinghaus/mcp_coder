# Summary — #1725: status label updates when a workflow build starts; issue list every 70 s

Part of epic #1719.

## Goal

A build dispatched by another process (scheduled `coordinator --all` job, manual
`mcp-coder coordinator`) shows its busy status label in the hub within ~15 s of the
`jenkins` source seeing the build, instead of after the next 3-min `issue_cache` run.
Label changes made by hand on GitHub show within ~70–80 s.

## Architectural / design changes

1. **`issue_cache` interval 3 min → 70 s** (`IssueCacheSource.interval`).
   Not 60 s: mcp-workspace skips a repo fetched within `DUPLICATE_PROTECTION_SECONDS`
   (60 s, `abs(elapsed) <= 60`) and sources are timed start-to-start, so 60 s would
   skip repos and refresh them only about every 2 min.

2. **New global fact `STARTED_BUILDS`** (producer: `jenkins` source).
   - Payload: `frozenset[StartKey]`, `StartKey = tuple[IssueKey, str]` = `(issue key, step)`.
   - Content: pairs that are currently **queued** (queue `LABEL`) or **running**
     (incl. a waiting build with a `LABEL` parameter) and that appeared **after the
     baseline**. A pair stays listed while it is seen and drops out when neither a
     queue item nor a running build of that step is seen any more — this is the
     "episode" used for dedup.
   - Baseline: a new pair counts only when its repo's `executor_job_path` was read by
     the previous poll (`_previous_paths`). That covers the first poll (empty set) and
     newly read job paths. A hub start with builds already running publishes nothing.
   - Jenkins not configured → state reset, fact not published (like `FINISHED_BUILDS`).

3. **`build_refresh` re-reads on build start as well as on build finish.**
   - Reads `STARTED_BUILDS`; per listed pair it triggers one `refresh_issue_in_cache`
     when the issue's cached labels (snapshot) lack `BUSY_OF_STEP[step]`.
     Busy label already present → handled without a request.
   - Skipped entirely while the Launch bot cycle runs
     (`ctx.snapshot.cycles["launch_bot"].running`); after the cycle its label patch is
     in the snapshot, so the hub's own dispatch costs no request. `launch_bot.py` is
     not changed.
   - Retry: after a read that still lacks the busy label, retry on the next `jenkins`
     poll (gate: `STARTED_BUILDS.fetched_at` newer than at the last read), at most
     3 retries (4 reads), only while the issue holds the step's dispatch label or no
     `status-*` label. Any other status label, the busy label, or the issue gone →
     handled.
   - One read per issue per run, shared by finished and started triggers.
   - Errors: rate limit propagates, no read state committed (retried after the pause);
     other errors use the existing `RETRY_BASE`/`RETRY_MAX` back-off (one `_failures`
     dict keyed by `BuildKey` or `StartKey`). Stale-label retries are counted
     separately (`_start_reads`), not in the failure back-off.
   - Episode ends when the pair leaves `STARTED_BUILDS`; state is trimmed to listed
     pairs, so a later build of the same step triggers again.

4. **No predicted label overlay.** The row shows the label GitHub / the cache holds;
   the Jenkins column shows the running build meanwhile.

5. **Dropped:** re-reading the shared issue cache file on mtime change.

Not changed: `launch_bot.py`, M2 mismatch rule (`label_mismatch.py`) — its false alarm
"build running, label not busy" disappears because the label now updates.

## Files

| Path | Change | Step |
|------|--------|------|
| `src/mcp_coder/hub/core/sources/issue_cache.py` | modify: interval 70 s + comment | 1 |
| `tests/hub/core/sources/test_issue_cache.py` | modify: interval assertion | 1 |
| `docs/hub/data-model.md` | modify: §4.2 interval (1); §3 `STARTED_BUILDS` row (2); §5.2 start re-read (3) | 1, 2, 3 |
| `docs/hub/data-inventory/hub-memory-and-settings.md` | modify: issue interval 70 s | 1 |
| `src/mcp_coder/hub/core/sources/jenkins.py` | modify: `StartKey`, `STARTED_BUILDS`, pair tracking | 2 |
| `tests/hub/core/sources/test_jenkins_started.py` | create | 2 |
| `src/mcp_coder/hub/core/sources/build_refresh.py` | modify: start trigger, retries, shared read loop | 3 |
| `tests/hub/core/sources/test_build_refresh_started.py` | create | 3 |

No new packages or modules besides the two test files.

## Steps

1. `issue_cache` interval 70 s (+ docs).
2. `jenkins` source publishes `STARTED_BUILDS`.
3. `build_refresh` re-reads the issue of a started build (+ docs).

## PR note

The PR must state the steady-state GitHub request cost of the 70 s `issue_cache`
(core, search, GraphQL budget, measured with the rate-limit footer before / after).
That needs a live hub run; it is not part of the implementation steps.
