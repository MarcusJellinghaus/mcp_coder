# Step 3 — `pr_health` fact source

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_3.md`.
> Precondition: `mcp_coder.workflows.pr_health.assess.assess_pr` accepts
> `first_hit_only` and `log_level`, and `PrHealth` has `lookup_error`,
> `branch_status`, `ci_running`; if not, write one line to
> `pr_info/.blocked.txt` and stop. TDD: write
> `tests/hub/core/sources/test_pr_health.py` first. Follow the injected-clock
> pattern of `hub/core/sources/rate_limit.py`. Run pylint, mypy, ruff,
> lint-imports, tach, vulture and the fast pytest run; all must pass. Format
> with `run_format_code`. One commit: "feat(hub): add pr_health fact source".

## WHERE

- new `src/mcp_coder/hub/core/sources/pr_health.py`
- `src/mcp_coder/hub/core/sources/__init__.py` (register)
- new `tests/hub/core/sources/test_pr_health.py`
- `tests/hub/core/test_app.py::test_sources_are_registered` (append `PrHealthSource`)

## WHAT

```python
SOURCE_NAME = "pr_health"
PR: PartKey[PrHealth] = PartKey(SOURCE_NAME)          # == source name (facts stored per producer)
RECHECK = timedelta(minutes=2)
GRACE = timedelta(seconds=5)    # scheduler jitter: a run this close to next_due counts as due
PR_RANGE_IDS: frozenset[str] = frozenset({
    "pr_created", "merge_conflict", "fixing_merge_conflict", "merge_conflict_failed",
    "pr_merge_conflict", "failing_ci", "fixing_ci", "ci_fix_failed", "pr_ci_failed",
    "pr_review_comments", "merge_failed",
})

def is_final(health: PrHealth) -> bool:
    """False for: no PR, lookup_error, CI running, ci_status 'none',
    mergeable_state 'unknown', trusted author with alerts_final False."""

@dataclass(frozen=True)
class _Entry:
    fact: Fact[PrHealth]
    next_due: datetime | None          # None = final, re-assess every run

class PrHealthSource:
    name = SOURCE_NAME
    cost: Literal["github"] = "github"
    interval = RECHECK
    after: tuple[str, ...] = ("issue_cache",)
    def __init__(self, *, clock: Callable[[], datetime] = utc_now) -> None: ...
    def enabled(self, settings: Settings) -> bool: ...        # True
    def poll(self, ctx: PollContext) -> SourceResult: ...
    def _assess_repo(self, repo: RepoRef, items: list[tuple[IssueKey, IssueData]],
                     names: dict[str, str], trusted: frozenset[str],
                     now: datetime) -> dict[IssueKey, Fact[PrHealth]]: ...
    def _remember(self, key: IssueKey, health: PrHealth, now: datetime) -> Fact[PrHealth]: ...
    def _failed(self, key: IssueKey, error: str, now: datetime) -> Fact[PrHealth]: ...
```

## HOW

- Imports: `assess_pr`, `PrHealth` from `mcp_coder.workflows.pr_health.assess`;
  `BranchLookupCache`, `PullRequestCache`, `CIResultsManager`,
  `IssueBranchManager`, `PullRequestManager`, `RepoIdentifier`, `IssueData`,
  `get_trusted_commenters` from `mcp_coder.mcp_workspace_github`;
  `build_label_lookups`, `get_labels_config_path`, `load_labels_config` from
  `mcp_coder.config.label_config`; `raise_if_rate_limited` from
  `mcp_coder.workflow_utils.rate_limit`; `utc_now` from `..rate_budget`.
- Per poll: labels config and `id_to_name` loaded once; `get_trusted_commenters()`
  once, only when something is due.
- `assess_pr(issue, branch_cache=..., pr_cache=..., ci_manager=...,
  trusted=trusted, review_label_name=names["pr_review_comments"],
  created_label_name=names["pr_created"], first_hit_only=False,
  log_level=logging.INFO)`.
- Caches: `url = RepoIdentifier.from_repo_url(repo.repo_url).https_url`;
  `BranchLookupCache.load(IssueBranchManager(repo_url=url))`,
  `PullRequestCache.load(PullRequestManager(repo_url=url))`,
  `CIResultsManager(repo_url=url)`; save as `check_pr_health` does:
  `try: pr_cache.save() finally: branch_cache.save()` in the outer `finally`.
- Every `except Exception` calls `raise_if_rate_limited(exc)` first, so a rate
  limit escapes `poll` (engine pause); anything else is isolated.
- Register: `SOURCES = [IssueCacheSource(), SessionsSource(), RateLimitSource(), PrHealthSource()]`.
- Module docstring: read-only, never writes labels; non-final PRs throttled;
  the source returns a fact for every selected key every run because its
  results replace the previous run's facts.

## ALGORITHM

```
poll: now = clock(); names = id_to_name; pr_names = {names[i] for i in PR_RANGE_IDS if i in names}
  selected = {k: issue for k in ctx.active_keys if (issue := ctx.snapshot.issues.get(k))
              and issue["state"] == "open" and pr_names & set(issue["labels"])}
  drop memory keys not in selected; facts = {}; due = defaultdict(list)
  for k, issue in selected: e = memory.get(k)
      if e and e.next_due and now < e.next_due - GRACE: facts[k] = e.fact
      elif (repo := ctx.repos.by_full_name(k[0])) is None: facts[k] = _failed(k, "repo not configured", now)
      else: due[repo].append((k, issue))
  for repo, items in due: facts |= _assess_repo(...)   # cache setup failure → _failed for all items
  return SourceResult(facts=facts)
```

`_remember`: `error = "PR lookup failed: " + ", ".join(lookup_error)` if any;
store `_Entry(Fact(health, now, error), None if is_final(health) else now + RECHECK)`.
`_failed`: keep the previous value:
`Fact(prev.fact.value if prev else None, now, error)`, stored with
`next_due = now + RECHECK`.

## DATA

- `SourceResult(facts={IssueKey: Fact[PrHealth]})`; `Fact.fetched_at` = assessment
  time (or the stored one for not-due keys); `Fact.error` set on partial or failed.

## Tests (`tests/hub/core/sources/test_pr_health.py`)

Fresh `PrHealthSource(clock=FakeClock())` per test; monkeypatch the module's
`assess_pr`, `BranchLookupCache`, `PullRequestCache`, `CIResultsManager`,
`IssueBranchManager`, `PullRequestManager`, `get_trusted_commenters` with
counting fakes. Build `PollContext` from `make_snapshot(issues=...)`,
`make_registry("repo")`, `Settings({})`, `active_keys`. Cases:

- Selection: only active, open, PR-range issues (held ones included); a
  `status-07` issue and a non-active key get no fact.
- One `PullRequestCache` / `BranchLookupCache` load and one save each per repo
  per run, two repos → two each; `assess_pr` called with `first_hit_only=False`,
  `log_level=logging.INFO`.
- Throttle (table of non-final `PrHealth` variants): second poll 1 min later →
  no `assess_pr` call, same `Fact` returned; 2 min later → called again.
  Final `PrHealth` → called on every poll. `is_final` table test.
- Jitter: an extra run (e.g. triggered by `after=("issue_cache",)`) 3 s before
  next_due (within `GRACE`) → `assess_pr` called for the non-final PR; a run
  1 min after the assessment → still not called.
- Removed issue (no longer active) → dropped from memory, no fact.
- Partial `lookup_error=("ci",)` on the first assessment → fact value is that
  `PrHealth`, `error` set.
- Per-issue `RuntimeError` → that key `Fact(previous value, error)`, other
  keys fine, caches still saved; cache-load `RuntimeError` → every key of that
  repo errored, other repo fine.
- `GitHubRateLimitError` from `assess_pr` propagates out of `poll`, caches saved.
- `test_app.py::test_sources_are_registered` lists `PrHealthSource` last.
