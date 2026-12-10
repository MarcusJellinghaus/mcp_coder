# Summary — #1728: Refresh issue also re-checks the row's PR, bypassing caches

## Goal

The row action **Refresh issue** (`hub/core/actions/refresh_issue.py`, also run by
double-clicking the Status cell) today re-reads only the issue. After this change it
also makes the `pr_health` source re-assess the row's PR at once, with every cached
result bypassed (open-PR snapshot, mergeable state, CI, alerts, feedback,
`label_events`) and the issue's branch-lookup cache entry dropped. An issue the
`pr_health` source does not assess gets the issue re-read only, as today.

Depends on mcp-workspace #478 (merged): `PullRequestCache.load(pr_manager, *,
bypass_prs=frozenset[int])` and `invalidate_branch_entry(repo_identifier,
issue_number)` in `mcp_workspace.github_operations.caching.branches`.

## Architectural / design changes

The action cannot talk to the source directly (different threads, no source handle in
`ActionContext`). The request travels through the engine as **force marks**:

```
hub-action        refresh_issue ─► ActionResult(issues=…, refresh={"pr_health": False},
                                                force={"pr_health": {key}})
hub-publish       ActionRunner._finish: merge ─► publish ─► force(result.force)   (inside try)
                                     └─► set_result ─► refresh("pr_health")
                  SourceRunner.add_forced: ItemState.forced |= keys   (under sched_lock)
                  SourceRunner.start_source: take ItemState.forced (same lock block as
                                     running=True) ─► PollContext.forced
hub-source        PrHealthSource.poll: forced key = due regardless of next_due
                  _assess_repo: invalidate_branch_entry per forced key,
                                PullRequestCache.load(bypass_prs=known PR numbers)
hub-publish       _finish_source: outcome != DONE ─► put taken marks back (union) in
                                     _release_source, before a queued re-run starts
```

Design points:

- **New data fields (all with defaults, so existing builders keep working):**
  - `ActionResult.force: Mapping[str, frozenset[IssueKey]]` — source name → keys whose
    next run re-checks them bypassing caches. Generic (no `pr_health` knowledge in
    the engine).
  - `ItemState.forced: frozenset[IssueKey]` — pending marks of one source, guarded by
    the engine's `sched_lock`. Immutable set: take = swap with `frozenset()`,
    add / put back = `|=`.
  - `PollContext.forced: frozenset[IssueKey]` — the marks this run took.
- **Mark lifetime:** set in `ActionRunner._finish` only after merge **and** publish
  succeed; taken by any run (timer, follower, requested) in `start_source`; put back
  on any outcome other than `DONE`. A refresh during a rate-limit pause leaves the
  marks in `ItemState` (`start_source` returns before the lock), so the first run
  after the pause applies them. A mark set while the source runs waits for the
  queued re-run.
- **One selection rule:** `is_assessed(key, issue, active_keys, parents) -> bool` in
  `sources/pr_health.py`, used by `PrHealthSource.poll` and by the action, so the
  action marks exactly the issues the source assesses.
- **Forced run = normal run + forced keys:** a forced key that the run selects counts
  as due; per repo, `bypass_prs` = PR numbers known in the source memory for that
  repo's forced keys (empty → snapshot not forced; the ≤ 60 s snapshot finds a new
  PR). A forced key the run does not select is dropped.
- **Branch cache in the source, not the action:** `_assess_repo` calls
  `invalidate_branch_entry` with the identifier built from `repo.repo_url` (same file
  as `BranchLookupCache`, correct on GHE), before `BranchLookupCache.load`. It
  repeats on every forced attempt, including after a put-back.
- **Wiring:** one new `ActionRunner` constructor callback `force`, wired in
  `engine.py` to `SourceRunner.add_forced` (no wrapper on `HubEngine`).
- No UI change: no success message, no "re-checking" indicator.

## Files

| Path | Change | Step |
|------|--------|------|
| `src/mcp_coder/mcp_workspace_github.py` | export `invalidate_branch_entry` | 1 |
| `src/mcp_coder/hub/core/sources/base.py` | `PollContext.forced` | 1 |
| `src/mcp_coder/hub/core/sources/pr_health.py` | `is_assessed`; forced keys due; `bypass_prs`; branch invalidation | 1 |
| `tests/hub/core/sources/test_pr_health.py` | fakes take `bypass_prs`, record invalidation; forced-run tests | 1 |
| `src/mcp_coder/hub/core/results.py` | `ActionResult.force` | 2 |
| `src/mcp_coder/hub/core/scheduler.py` | `ItemState.forced` | 2 |
| `src/mcp_coder/hub/core/engine_sources.py` | `add_forced`; take in `start_source`; put back in `_release_source` | 2 |
| `src/mcp_coder/hub/core/engine_actions.py` | `force` callback, called in `_finish` | 2 |
| `src/mcp_coder/hub/core/engine.py` | wire `force=self._source_runner.add_forced` | 2 |
| `tests/hub/core/test_engine_actions.py` | marks set after merge + publish, none after failure | 2 |
| `tests/hub/core/test_engine_sources.py` | take / pass / put back / re-run tests | 2 |
| `tests/hub/core/test_engine_rate_limit.py` | put back over a rate-limit pause | 2 |
| `src/mcp_coder/hub/core/actions/refresh_issue.py` | mark assessed issues, request `pr_health` refresh | 3 |
| `tests/hub/core/actions/test_refresh_issue.py` | assessed / not assessed tests | 3 |
| `docs/hub/architecture.md` | "One issue" and "PR health" rows | 3 |
| `docs/hub/data-model.md` | §4.6 one sentence | 3 |

No new modules or folders.

## Steps

1. `pr_health` source: selection helper and forced run (`step_1.md`).
2. Engine: force marks from action result to `PollContext.forced` (`step_2.md`).
3. `refresh_issue` marks the row for `pr_health`; docs (`step_3.md`).

## Checks per step

`run_format_code`, `run_mypy_check`, `run_ruff_check`, and pytest with the unit filter
from `.claude/CLAUDE.md` on the changed test files; full unit suite in the last step.
