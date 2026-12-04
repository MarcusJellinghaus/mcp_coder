# Hub — mcp-workspace improvements

Status: draft. Becomes one or more issues in [mcp-workspace](https://github.com/MarcusJellinghaus/mcp-workspace). Requirements: [requirements.md](requirements.md); design: [architecture.md](architecture.md).

## What exists

Paths are in `src/mcp_workspace/github_operations/`.

- **Issue cache** per repo: `get_all_cached_issues(repo_identifier, issue_manager, force_refresh, cache_refresh_minutes, additional_issues)` (`issues/cache.py`). Full refresh lists open issues; incremental lists `state=all, since=...`. Calls within 60 s return the cache unchanged. File: `<user app data>/mcp_coder/coordinator_cache/<repo>.issues.json`.
- **`IssueData`** (`issues/types.py`): number, title, body, state, labels (names only), assignees, user, timestamps, url, plus dependency **counts**: `blocked_by_open`, `blocked_by_total`, `blocking_total`. The counts come free with the list payload (`issue_dependencies_summary`).
- **Edges, per issue**: `IssueManager.list_dependencies(repo, n, "blocked_by" | "blocking")` returns `DependencyRef(repo_full_name, number, state)`, one REST call per issue and kind, cross-repo. `list_sub_issues(parent)` is one call per parent. No child → parent lookup.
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

Fetch strategy:

1. Counts are free; fetch edge lists only for issues whose counts are non-zero, and re-fetch only when the counts or `updated_at` changed.
2. Prefer one paginated GraphQL query per repo over open issues (`parent`, `subIssuesSummary`, `blockedBy`, `blocking`) to one REST call per issue and kind. **To verify:** the GraphQL field names for issue dependencies, and whether adding a link changes `updated_at`. The existing `cache_dependencies.py` re-read logic suggests it doesn't always.
3. Cross-repo refs are stored as refs only. The hub joins them across the per-repo caches.

### W-2 Cross-process lock on cache files

The hub and the CLI (`coordinator run`, Jenkins jobs updating labels) can write the same cache file. Put a file lock around the read-modify-write in `_store.py` and the `cache_labels.py` helpers, with a short timeout. This removes "last writer wins".

### W-3 Refresh one issue in the cache (R-71)

`refresh_issue_in_cache(repo_identifier, issue_manager, number) -> IssueData`: one GET, written into the cache, including W-1 fields when counts are non-zero. Used on double-click of the Status cell and when a build finishes.

### W-4 Rate-limit budget

Keep `remaining`, `limit` and `reset_at` from the last REST and GraphQL responses, readable through `get_rate_limit_status()`. The hub shows it in the footer and stretches poll intervals when it runs low.

### W-5 Label timeline for the issue history (R-52)

`get_issue_events` exists. Check that it returns `labeled` / `unlabeled` events with time and actor in one paginated call; if not, add `get_label_timeline(n) -> list[LabelEvent]`. Fetched only when the history view opens.

## Not needed in mcp-workspace

- Combining several repos: stays in mcp-coder, which knows the configured repos.
- Label colours: mcp-coder reads them from its own `labels.json`.
- PR health assessment: mcp-coder assembles it from the existing PR cache slots.

## Order

W-1 and W-3 first (work groups and quick refresh). W-2 before the hub's Launch bot toggle runs next to Jenkins jobs. W-4 and W-5 are independent.
