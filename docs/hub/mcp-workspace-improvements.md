# Hub — mcp-workspace improvements

Status: agreed. Tracked as three issues in mcp-workspace: MW1 = [#450](https://github.com/MarcusJellinghaus/mcp-workspace/issues/450), MW2 = [#451](https://github.com/MarcusJellinghaus/mcp-workspace/issues/451), MW3 = [#452](https://github.com/MarcusJellinghaus/mcp-workspace/issues/452) (epic [mcp_coder#1561](https://github.com/MarcusJellinghaus/mcp_coder/issues/1561)). Requirements: [requirements.md](requirements.md); design: [architecture.md](architecture.md).

| Step | Items |
|---|---|
| MW1 | W-1 links in the cache, W-3 refresh one issue |
| MW2 | W-2 cross-process lock |
| MW3 | W-4 rate-limit budget, W-5 label timeline (mostly a check), W-6 PR approval state |

## What exists

Paths are in `src/mcp_workspace/github_operations/`.

- **Issue cache** per repo: `get_all_cached_issues(repo_identifier, issue_manager, force_refresh, cache_refresh_minutes, additional_issues)` (`issues/cache.py`). Full refresh lists open issues; incremental lists `state=all, since=...`. Calls within 60 s return the cache unchanged. `additional_issues` re-reads named issues in the same call. File: `<user app data>/mcp_coder/coordinator_cache/<repo>.issues.json`.
- **`IssueData`** (`issues/types.py`): number, title, body, state, labels (names only), assignees, user, timestamps, url, plus dependency **counts**: `blocked_by_open`, `blocked_by_total`, `blocking_total`. The counts come free with the list payload (`issue_dependencies_summary`).
- **Edges, per issue**: `IssueManager.list_dependencies(repo, n, "blocked_by" | "blocking")` returns `DependencyRef(repo_full_name, number, state)`, one REST call per issue and kind, cross-repo. `list_sub_issues(parent)` is one call per parent. PyGithub's `Issue` exposes `parent_issue_url`; mcp-workspace doesn't read it yet.
- **REST, not GraphQL**, by choice (mcp-workspace #294): PyGithub types the REST endpoints, not the GraphQL ones.
- **Link changes don't move `updated_at`** (live test in mcp-workspace #431): adding or removing a dependency link, or closing a blocker, leaves the blocked issue's `updated_at` unchanged, so the incremental `since` refresh misses them. The cache therefore re-reads every open cached issue with an open blocker on each incremental refresh, plus the issues an `is:blocked` search reports (`issues/cache_dependencies.py`). Blockers are not re-read, so a blocker's `blocking` side goes stale.
- **PRs**: `PullRequestCache` (open PRs, plus mergeable state, CI, code-scanning alerts and review feedback per PR, keyed on the issue's `updated_at`), `BranchLookupCache` (issue → branch). No PR review approval data: `PRFeedback` has no approval field, and the review parser drops every node except `CHANGES_REQUESTED`, although the query already fetches `latestOpinionatedReviews` with their state.
- **Label writes into the cache**: `update_issue_labels_in_cache`, `set_issue_labels_in_cache`.
- **Writes are atomic** (temp file + `os.replace`), but there is **no cross-process lock**: last writer wins. `get_all_cached_issues` loads the file, makes network calls, then saves.
- **Label events**: `get_issue_events(n, event_type)` returns `labeled` / `unlabeled` events with time and actor.
- **Rate limits**: `GitHubRateLimitError(reset_at)`; no tracking of the remaining budget.

## Gaps and proposals

### W-1 Dependency and hierarchy edges in the cache (needed for work groups, R-12, R-13, R-21..R-23)

Add to `IssueData` (all `NotRequired`, so old caches stay readable; schema version bump to v3):

| Field | Type | Meaning |
|---|---|---|
| `sub_issues_total`, `sub_issues_completed` | `int` | From `sub_issues_summary`; drives "3 of 10 done". |
| `sub_issues` | `list[IssueRef]` | On a parent: its children (`repo_full_name`, `number`, `state`), cross-repo kept as refs. |
| `parent` | `IssueRef \| None` | On a child, only if the live test shows `parent_issue_url` in the list payload; otherwise the hub derives it from `sub_issues`. |
| `blocked_by` | `list[IssueRef]` | Blocker refs with state. No `blocking` list: the hub inverts `blocked_by` (D-17). |

Fetch strategy (REST):

1. **Blocked-by lists** only for issues whose counts are non-zero, re-checked on each incremental refresh, alongside the existing blocked re-read (`updated_at` doesn't change with links).
2. **Blocking side** is derived in mcp-coder by inverting `blocked_by` across all repos' caches; the hub has them all. This avoids stale `blocking` lists on blockers, which are never re-read. Rejected: an extra `is:blocking` search per refresh.
3. **Parent / child**: parents are issues with `sub_issues_total > 0`; their sub-issues are listed once per parent into `sub_issues`. mcp-workspace needs no knowledge of mcp-coder's epic labels.
4. Cross-repo refs are stored as refs only. The hub joins them across the per-repo caches.
5. **Live test in MW1:** whether adding or removing a sub-issue link moves the parent's or child's `updated_at`, and whether `parent_issue_url` is filled in the list payload. If links don't move `updated_at`, sub-issue lists are re-checked on each incremental refresh like dependency lists.
6. **Rollout:** an install still on schema v2 forces a full refresh on every poll once another install wrote v3; update the hub machine and Jenkins agents together.

### W-2 Cross-process lock on cache files

The hub (including its Launch bot), the CLI (`mcp-coder coordinator`) and Jenkins jobs updating labels can write the same cache file at the same time.

- A lock around every save, with a short timeout; never held across network calls.
- `get_all_cached_issues` reloads the file and merges under the lock before saving: keys this call fetched take its version, every other key keeps the disk version (label writes and single-issue refreshes made in between survive).
- Lock helper: extract the msvcrt / fcntl lock in `traffic_log.py` into a public, stdlib-only `file_lock(path, timeout)`; mcp-coder-utils has none and `filelock` is not a dependency. mcp-coder uses the same helper, through its `mcp_workspace` shim, for its dispatch lock (G6) and single-instance lock (H1b) (D-29), so it takes a non-blocking mode (`timeout=0`) and may be held for a whole cycle there.

### W-3 Refresh one issue in the cache (R-71)

`refresh_issue_in_cache(repo_identifier, issue_manager, number) -> IssueData | None`: one raw issue read (not `find_issue`), then a forced re-list of its non-zero link lists and a triggered sub-issue re-list of its old and new parent, so a few calls; written into the cache through the same locked helper, including W-1 fields when counts are non-zero. `None` when the issue is gone (404 / 410) or was transferred; its cache entry is dropped. Used on double-click of the Status cell (F7) and when a build finishes (F2). The only reliable one-issue refresh: `get_all_cached_issues(additional_issues=[n])` skips a cached issue younger than `cache_refresh_minutes`.

### W-4 Rate-limit budget

Keep `remaining`, `limit` and `reset_at` from the last REST and GraphQL responses, readable through `get_rate_limit_status()`. The hub shows it in the footer and stretches poll intervals when it runs low (R-109).

### W-5 Label timeline for the issue history (R-52)

`get_issue_events` already returns `labeled` / `unlabeled` events with time and actor. Remaining gaps: a filter for both event types in one call, an extra issue GET per call, and the 30-per-page default. Fetched only when the history view opens.

### W-6 PR approval state (R-41)

`fetch_review_data` already fetches `latestOpinionatedReviews { nodes { state } }`, but `_parse_changes_requested` keeps only `CHANGES_REQUESTED` nodes (`_pr_feedback_sources.py:187`) and `PRFeedback` has no approval field (`pr_types.py:83-92`). Collect the `APPROVED` nodes in a sibling parser and add e.g. `approved_by: list[str]` to `PRFeedback`. No extra request. Optionally add `reviewDecision` to the same `pullRequest { }` block.

## Not needed in mcp-workspace

- Combining several repos and inverting blocked-by links: stays in mcp-coder, which knows the configured repos.
- Epic labels: mcp-coder's `labels.json` flags them; mcp-workspace finds parents by `sub_issues_total`.
- Label colours: mcp-coder reads them from its own `labels.json`.
- PR health assessment: mcp-coder assembles it from the existing PR cache slots.

## Order

All three steps are part of Phase 1 and can run in parallel. MW1 before the hub's build-finished refresh (F2), work groups (F5) and quick refresh (F7); MW2 before the hub window (H1b, single-instance lock) and the coordinator's dispatch lock (G6, used by the Launch bot F4); MW3 (W-4, W-5, W-6) before the rate-limit footer (F14), the history view (F10) and the PR column's "approved" state (F3).
