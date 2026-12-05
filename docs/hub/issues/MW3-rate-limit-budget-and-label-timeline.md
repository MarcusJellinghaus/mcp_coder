<!--
title: Rate-limit budget readout, label timeline and PR approval state
repo: MarcusJellinghaus/mcp-workspace
labels: [enhancement, github]
step: MW3
depends_on: []
blocks: [F14, F10]
-->

**Blocked by** nothing. Part of epic {{EPIC}} (step MW3).

## Purpose

The mcp-coder hub shows the GitHub rate-limit budget in its footer and stretches its polls when the budget runs low. It also shows an issue's status history. Today a rate limit is only visible once it has been hit (`GitHubRateLimitError`), and the history needs label events in one cheap call. After this issue, both are available to library callers.

## Scope

### A. Rate-limit budget (W-4)

What exists today:
- `GitHubRateLimitError(message, reset_at)` (`caching/errors.py`).
- `_LoggingGithubRetry.sleep` (`_client.py`) logs long waits.
- The traffic log writes `x-ratelimit-resource` and `remaining` per request, but only when it is on (`_install_traffic_log`).
- PyGithub keeps `rate_limiting` / `rate_limiting_resettime` per client. They come from the last response of any resource, so a search or GraphQL response overwrites the core values. And the hub uses many clients (one per manager), so they aren't usable as they are.

Change:
- **Record from every response:** a thread-safe, process-wide record per `(api host, resource)` of `limit`, `remaining`, `used`, `reset_at`, `observed_at`, taken from the `x-ratelimit-*` headers.
  - Hook: turn `_install_traffic_log`'s `__requestRaw` wrapper into one wrapper that is always installed. It records the headers and writes the traffic line when the log is on. `_LoggingGithubRetry.increment` records the headers of retried 403 / 429 responses too.
  - Verify in analysis that GraphQL (`resource: graphql`) and search pass through the same wrapper.
  - If PyGithub's internals have changed (the existing "traffic log disabled" path), the budget is simply unknown.
- **API:** `get_rate_limit_status() -> dict[str, RateLimitStatus]`, keyed by resource (`core`, `search`, `graphql`, …), in a new module `github_operations/rate_limit_status.py`. It is exported from `github_operations/__init__.py`.
  - Optional fresh read: `GET /rate_limit` (`Github.get_rate_limit()`), which does not count against the primary limit. Useful at hub start, before any call. Either a `refresh` argument that takes a manager, or a separate function; settle in analysis.
- **Accuracy:** the budget belongs to the token, across processes (CLI, Jenkins, MCP server). Each header carries the global remaining at that moment, so a record is correct as of `observed_at`, and the caller shows its age.
- `traffic_log.py` stays stdlib-only: the record lives outside it.

### B. Label timeline (W-5)

Checked in the code: `EventsMixin.get_issue_events(n, event_type=None)` (`issues/events_mixin.py`) reads `GET /issues/{n}/events`. It returns `EventData(event, label, created_at, actor)`, and `labeled` / `unlabeled` events carry the label name. So no `get_label_timeline` is needed. Remaining gaps:
- `event_type` takes one type. The history needs `labeled` and `unlabeled`, plus `closed` / `reopened`. Add `event_types: Collection[IssueEventType] | None`, and keep `event_type` working for `PullRequestCache._label_events` (`caching/pull_requests.py`).
- Cost: it GETs the issue first (`_get_issue_checked`, the transfer guard), then pages through the events at PyGithub's default 30 per page. A bot-heavy issue has many label swaps. Build the list as `list_dependencies` does (`PaginatedList` with `per_page` 100), so most issues need two requests.
- Not cached: it is fetched only when the history view opens (R-52).

### C. PR approval state (W-6)

- `fetch_review_data` (`github_operations/_pr_feedback_sources.py`) already fetches `latestOpinionatedReviews(first: 100) { nodes { state ... } }` (lines 309-311), but `_parse_changes_requested` keeps only `CHANGES_REQUESTED` nodes (line 187), and `PRFeedback` (`pr_types.py:83-92`) has no approval field.
- Add a sibling parser for `APPROVED` nodes and a field such as `approved_by: list[str]` on `PRFeedback`. Same response, no extra request. Optionally add `reviewDecision` to the `pullRequest { }` block (line 298) as one more scalar.
- Used by mcp-coder's read-only PR-health check (`PrHealth.approved`, step G3) and the hub's PR column (F3).

## Requirements covered

- **W-4**: rate-limit budget. Feeds R-109 and N-02 (F14).
- **W-6**: PR approval state. Feeds R-41 "approved" (G3, F3).
- **W-5**: label timeline. Feeds R-52 (F10).

## Out of scope

- Footer segment and poll stretching: mcp_coder F14.
- History view and Jenkins builds in it: mcp_coder F10.
- Caching events, and an MCP tool for the budget (add one later if wanted).

## Acceptance criteria

- [ ] After any REST, search or GraphQL call, `get_rate_limit_status()` returns that resource's `limit`, `remaining`, `reset_at` and `observed_at`. Before any call, it returns an empty dict.
- [ ] Records come from every client in the process and are per resource. A search call doesn't overwrite `core`.
- [ ] With the traffic log off, the wrapper still records. With it on, the traffic lines are unchanged (`tests/github_operations/test_client_traffic_log.py`, `test_traffic_log.py`).
- [ ] Fresh read via `GET /rate_limit` available, as decided.
- [ ] `get_issue_events` accepts several event types. One call returns labeled, unlabeled, closed and reopened events in order, with `created_at` and `actor`.
- [ ] Events are listed with `per_page` 100. `PullRequestCache._label_events` behaves as before.
- [ ] Tests: new `tests/github_operations/test_rate_limit_status.py`, `test_client.py`, `issues/test_events_mixin.py`, `test_package_exports.py`.
- [ ] Merged to `main` (mcp_coder installs mcp-workspace unpinned from GitHub, no version bump).

## Decisions

- D-17 (REST) applies: no GraphQL timeline query.
- Open, for analysis:
  - `refresh` argument vs. a separate fetch function;
  - whether `RateLimitStatus` is a NamedTuple or a TypedDict;
  - whether `get_issue_events` keeps `event_type` or deprecates it.

## Dependencies / references

- Read first (mcp_coder repo): `docs/hub/mcp-workspace-improvements.md` (W-4, W-5), `docs/hub/requirements.md` (R-52, R-109, N-02), `docs/hub/architecture.md` (Risks: rate limit).
- Code: `_client.py` (`build_github_client`, `_install_traffic_log`, `_LoggingGithubRetry`), `traffic_log.py`, `caching/errors.py`, `issues/events_mixin.py`, `issues/manager.py` (`list_dependencies` as the `PaginatedList` pattern).
- Epic {{EPIC}}. Blocks {{F14}} and {{F10}}; {{F3}} uses W-6 when present (soft dependency, approval state).
