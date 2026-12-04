# Hub — mcp-workspace improvements

Status: draft. Becomes one or more issues in [mcp-workspace](https://github.com/MarcusJellinghaus/mcp-workspace). Requirements: [requirements.md](requirements.md); design: [architecture.md](architecture.md).

## What exists

Paths are in `src/mcp_workspace/github_operations/`.

- **Issue cache** per repo: `get_all_cached_issues(repo_identifier, issue_manager, force_refresh, cache_refresh_minutes, additional_issues)` (`issues/cache.py`). Full refresh lists open issues; incremental lists `state=all, since=...`. Calls within 60 s return the cache unchanged. File: `<user app data>/mcp_coder/coordinator_cache/<repo>.issues.json`.
- **`IssueData`** (`issues/types.py`): number, title, body, state, labels (names only), assignees, user, timestamps, url, plus dependency **counts**: `blocked_by_open`, `blocked_by_total`, `blocking_total`. The counts come free with the list payload (`issue_dependencies_summary`).
- **Edges, per issue**: `IssueManager.list_dependencies(repo, n, "blocked_by" | "blocking")` returns `DependencyRef(repo_full_name, number, state)`, one REST call per issue and kind, cross-repo. `list_sub_issues(parent)` is one call per parent. The REST payload has no parent field.
- **REST, not GraphQL**, by choice (mcp-workspace #294): PyGithub types the REST endpoints, not the GraphQL ones.
- **Link changes don't move `updated_at`** (live test in mcp-workspace #431): adding or removing a dependency link, or closing a blocker, leaves the blocked issue's `updated_at` unchanged, so the incremental `since` refresh misses them. The cache therefore re-reads every open cached issue with an open blocker on each incremental refresh, plus the issues an `is:blocked` search reports (`issues/cache_dependencies.py`).
- **PRs**: `PullRequestCache` (open PRs, plus mergeable state, CI, code-scanning alerts and review feedback per PR, keyed on the issue's `updated_at`), `BranchLookupCache` (issue → branch).
- **Label writes into the cache**: `update_issue_labels_in_cache`, `set_issue_labels_in_cache`.
- **Writes are atomic** (temp file + `os.replace`), but there is **no cross-process lock**: last writer wins.
- **Rate limits**: `GitHubRateLimitError(reset_at)`; no tracking of the remaining budget.

## Gaps and proposals

### W-1 Dependency and hierarchy edges in the cache (needed for work groups, R-12, R-13, R-21..R-23)

Add to `IssueData` (all `NotRequired`, so old caches stay readable after a schema bump):

| Field | Type | Meaning |
|---|---|---|
| `parent` | `IssueRef \| None` | Parent issue (`repo_full_name`, `number`). |
| `sub_issues_total`, `sub_issues_completed` | `int` | From `sub_issues_summary`; drives "3 of 10 done". |
| `blocked_by` | `list[IssueRef]` | Blocker refs with state. |
| `blocking` | `list[IssueRef]` | Blocked refs with state. |

Fetch strategy (REST):

1. **Blocker / blocking lists** only for issues whose counts are non-zero, re-checked on each incremental refresh, alongside the existing blocked re-read (`updated_at` doesn't change with links).
2. **Parent / child** by listing the sub-issues of each epic (issues with a label flagged `"epic": true` in mcp-coder's `labels.json`, passed in by the caller), one call per epic; each child gets `parent` from that listing. No per-child parent lookup.
3. Cross-repo refs are stored as refs only. The hub joins them across the per-repo caches.
4. **Live test in this issue:** whether adding or removing a sub-issue link moves the parent's or child's `updated_at`. If not, sub-issue lists are re-checked on each incremental refresh like dependency lists.

### W-2 Cross-process lock on cache files

The hub (including its Launch bot), the CLI (`coordinator run`) and Jenkins jobs updating labels can write the same cache file at the same time. Put a file lock around the read-modify-write in `_store.py` and the `cache_labels.py` helpers, with a short timeout. This removes "last writer wins".

### W-3 Refresh one issue in the cache (R-71)

`refresh_issue_in_cache(repo_identifier, issue_manager, number) -> IssueData`: one GET, written into the cache, including W-1 fields when counts are non-zero. Used on double-click of the Status cell and when a build finishes.

### W-4 Rate-limit budget

Keep `remaining`, `limit` and `reset_at` from the last REST and GraphQL responses, readable through `get_rate_limit_status()`. The hub shows it in the footer and stretches poll intervals when it runs low (R-109).

### W-5 Label timeline for the issue history (R-52)

`get_issue_events` exists. Check that it returns `labeled` / `unlabeled` events with time and actor in one paginated call; if not, add `get_label_timeline(n) -> list[LabelEvent]`. Fetched only when the history view opens.

## Not needed in mcp-workspace

- Combining several repos: stays in mcp-coder, which knows the configured repos.
- Label colours: mcp-coder reads them from its own `labels.json`.
- PR health assessment: mcp-coder assembles it from the existing PR cache slots.

## Order

All five are part of Phase 1. W-1 and W-3 first (work groups and quick refresh); W-2 before the hub's Launch bot lands. W-4 and W-5 are independent.
