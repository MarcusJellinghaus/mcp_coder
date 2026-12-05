<!--
title: Issue cache: dependency refs, sub-issue hierarchy and single-issue refresh
repo: MarcusJellinghaus/mcp-workspace
labels: [enhancement, github]
step: MW1
depends_on: []
blocks: [F2, F5, F7]
-->

**Blocked by** nothing. Part of epic {{EPIC}} (step MW1).

## Purpose

The mcp-coder hub groups issues into work groups (epic → sub-issues, blocked-by chains across repos) and refreshes one issue on demand. Today the issue cache holds only the dependency **counts** (`blocked_by_open`, `blocked_by_total`, `blocking_total`). The refs need `list_dependencies` per issue and kind, uncached. Nothing about sub-issues is cached, and there is no way to refresh one cached issue.

After this issue, `get_all_cached_issues()` returns blocked-by refs and the epic hierarchy (the hub derives the blocking side by inverting `blocked_by` across repos, D-17). `refresh_issue_in_cache()` updates one entry.

## Scope

### 1. Live test first (findings go into this issue before planning)

On `MarcusJellinghaus/mcpy_coder_integration_test`, as #431 did for dependency links:
- Add / remove a sub-issue link, close a child: does the parent's or the child's `updated_at` move? Does the parent's `sub_issues_summary` (`total`, `completed`) update at once?
- Does the issue **list** payload carry `sub_issues_summary` and `parent_issue_url` per issue? PyGithub's `Issue` parses `parent_issue_url` and `sub_issues_summary` when present (verified: `Issue.py:849-850, 869-871`); check whether the list payload fills them.
- Add a blocked-by link: does the **blocker's** `blocking_total` update at once? (#431 showed the blocked side only.) Informational: the hub uses inversion either way.

### 2. `IssueData` (`issues/types.py`)

New fields, all `NotRequired`. Readers use `.get()`.
- `sub_issues_total`, `sub_issues_completed: int | None`: from `sub_issues_summary`, read from `_rawData` by a helper `sub_issue_summary(issue)` next to `dependency_summary`. Same rules: no lazy GET, ints only.
- `blocked_by: list[IssueRefData] | None`. `None` = not fetched (count 0 or lookup failed); `[]` = fetched, nothing readable. No `blocking` list (D-17): blockers are never re-read, so it would go stale; the hub inverts `blocked_by` across all repos' caches.
- `sub_issues: list[IssueRefData] | None` on the parent, from the sub-issue listing (cross-repo children kept as refs).
- `parent: IssueRefData | None` on the child, only if the live test shows `parent_issue_url` in the list payload. Otherwise the hub derives it from `sub_issues`.
- `IssueRefData` is a TypedDict (`repo_full_name`, `number`, `state`). `DependencyRef` is a NamedTuple and would be written as a JSON array. Convert at the cache boundary.

### 3. Fetch in the cache: new module `issues/cache_links.py`

`cache.py` is about 650 lines. Call the new module after step 5b2 of `get_all_cached_issues`, on both full and incremental refresh.
- **Blocked-by lists:** for each open cached issue with `blocked_by_total > 0`, call `IssueManager.list_dependencies(repo, n, "blocked_by")`. Call it only when the list is missing or the counts differ from those stored with it, so an unchanged issue costs nothing.
  - Counts change only when an issue is re-read. The re-read set is the incremental list, `reread_blocked_issues` and `reread_newly_blocked_issues` (`cache_dependencies.py`), which covers the blocked side. No `is:blocking` search (rejected, D-17).
  - A link swapped for another (same count) is caught at the next full refresh (default 24 h).
- **Sub-issues:** list them for each open cached issue with `sub_issues_total > 0`. One paginated call per parent. Build it like `list_dependencies` (`PaginatedList`, `per_page` 50, items' `repository_url`). Not `list_sub_issues`: that GETs the parent first and stops at 30.
  - If the live test shows link changes don't move `updated_at`, re-list every open parent on each incremental refresh (epics are few).
- **Which issues are epics:** mcp-workspace doesn't know mcp-coder's `labels.json`. No parameter is needed: `sub_issues_total > 0` marks a parent, which matches D-92 ("any issue with sub-issues is a parent"). An epic without children needs no listing. Fallback if analysis prefers it: an `epic_numbers: Collection[int] | None` argument on `get_all_cached_issues`.
- **Failures:** as `_reread_keys`. A rate limit raises `GitHubRateLimitError` (`to_rate_limit_error`). Any other failure keeps the cached list and logs a warning. Log the number of link calls per refresh at debug level (`_log_cache_metrics`).

### 4. Schema version

`CACHE_SCHEMA_VERSION` goes from 2 to 3, so one full refresh fills the new fields. Mixed installs that still write v2 force a full refresh on every poll (`cache.py` comment above the constant). The release note says to update the mcp-coder tool env and the Jenkins agents together.

### 5. `refresh_issue_in_cache(repo_identifier, issue_manager, number) -> IssueData`

- Calls `issue_manager.get_issue(number)`, plus the blocked-by list when its count is non-zero and the sub-issue list when `sub_issues_total > 0`. `get_issue` also resolves `base_branch` (trust lookups), so it can cost more than one GET.
- Write: reload the file, replace this one entry and its `cached_at` stamp, save. Never touch `last_checked`, `updates_covered_through`, `last_full_refresh` or `version`. Generalise `_save_fetched_issues` (`cache.py`) into this one helper, so MW2 locks a single place.
- A transferred issue (`IssueIdentityMismatchError`) is dropped, as in `_reread_keys`. If `get_issue` returns its empty default (`number == 0`), the cache is left unchanged and the caller is told; the exception type is settled in analysis. A rate limit raises `GitHubRateLimitError`.
- Exported from `issues/__init__.py` and `github_operations/__init__.py` (`tests/github_operations/test_package_exports.py`).

## Requirements covered

- **W-1**: dependency and hierarchy edges in the cache. Feeds R-12, R-13, R-21, R-22, R-23 (F5).
- **W-3**: refresh one issue. Feeds R-71 (F7 double-click; F2 when a build finishes).

## Out of scope

- Cross-process lock on cache writes: MW2.
- Building work groups across repos, epic labels (`labels.json`, `Epic`): mcp_coder F5 and G4.
- GraphQL: rejected (D-17, #294).

## Acceptance criteria

- [ ] Live-test findings recorded in this issue. The chosen re-check strategy for links and sub-issues follows from them.
- [ ] `issue_to_data` sets `sub_issues_total` / `sub_issues_completed` from `_rawData`, with no lazy GET.
- [ ] After a refresh, open cached issues with `blocked_by_total > 0` carry `blocked_by` refs, cross-repo refs included. No `blocking` list is stored.
- [ ] Parents with `sub_issues_total > 0` carry `sub_issues` refs. No labels or epic list passed in.
- [ ] A blocked-by link added between two incremental refreshes appears on the blocked issue after the next one.
- [ ] An unchanged issue costs no link calls on an incremental refresh.
- [ ] Schema 3: a v2 cache gets one full refresh. v2 entries without the new fields still load.
- [ ] `refresh_issue_in_cache` updates one entry and its stamp and leaves the cache metadata alone. A rate limit raises `GitHubRateLimitError`.
- [ ] Tests:
  - `tests/github_operations/issues/test_types.py` and `test_dependency_summary.py` (summary helper).
  - New `test_cache_links.py`, modelled on `test_cache_dependencies.py` / `test_cache_newly_blocked.py`.
  - `test_cache_io.py` / `test_cache_refresh.py` (schema bump).
  - New `test_cache_refresh_issue.py`.
- [ ] Merged to `main` (mcp_coder installs mcp-workspace unpinned from GitHub, no version bump); the hub machine and the Jenkins agents update mcp-workspace together because of the schema v3 bump.

## Decisions

- D-17: REST only. Blocked-by lists only for non-zero counts, re-checked on incremental refresh; the blocking side is derived in the hub (no `blocking` list, no `is:blocking` search).
- D-92: epics are found by label in mcp-coder, or as any issue with sub-issues. This cache covers the second case on its own.
- Open, for analysis:
  - `parent` field (if the live test finds `parent_issue_url` in the list payload) in addition to `sub_issues`.
  - Error type for a missing issue in `refresh_issue_in_cache`.

## Dependencies / references

- Read first (mcp_coder repo): `docs/hub/mcp-workspace-improvements.md` (W-1, W-3), `docs/hub/architecture.md` (data sources table, concurrency), `docs/hub/open-decisions.md` (D-17, D-92).
- mcp-workspace #431 (counts, `list_dependencies`, `updated_at` finding), #432 (blocked-by writes), #294 (sub-issue tools, REST choice).
- Code: `issues/cache.py`, `issues/cache_dependencies.py`, `issues/types.py`, `issues/manager.py` (`list_dependencies`, `get_issue`), `issues/sub_issues_mixin.py`.
- Epic {{EPIC}}. Blocks {{F2}} (build-finished refresh), {{F5}} and {{F7}}.
