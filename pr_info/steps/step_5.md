# Step 5 — `refresh_issue_in_cache` shim export + `build_refresh` source

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_5.md` only. Write the tests first, then the code. Run pylint, pytest (fast unit tests, `-n auto`), mypy and lint-imports via the MCP tools until all pass, format, and make one commit.

## Precondition

`mcp_workspace.github_operations.issues` exports `refresh_issue_in_cache(repo_identifier, issue_manager, number) -> IssueData | None` (check with `mcp__mcp-tools-py__search_library_files`). If it does not, write one line to `pr_info/.blocked.txt` and stop. If `mcp_coder.mcp_workspace_github` already exports it (F7 merged first), skip the shim edit.

## WHERE

- Modified: `src/mcp_coder/mcp_workspace_github.py` (add `refresh_issue_in_cache` to the issues import and `__all__`)
- New: `src/mcp_coder/hub/core/sources/build_refresh.py`
- New: `tests/hub/core/sources/test_build_refresh.py`
- Modified: `src/mcp_coder/hub/core/sources/__init__.py` (append `BuildRefreshSource()` after `JenkinsSource()`)
- Modified: `src/mcp_coder/hub/core/sources/issue_cache.py` docstring: "Writes the shared issue cache (through `build_cached_issues_by_repo`); `build_refresh` writes single issues too."
- Modified: `tests/hub/core/test_app.py::test_sources_are_registered`

## WHAT

```python
SOURCE_NAME = "build_refresh"

class BuildRefreshSource:
    name = SOURCE_NAME
    cost: Literal["github"] = "github"
    interval = timedelta(seconds=60)
    after: tuple[str, ...] = (JENKINS_SOURCE,)          # "jenkins"

    def __init__(self, *, refresh: Callable[[RepoIdentifier, IssueManager, int], IssueData | None] = refresh_issue_in_cache,
                 manager_factory: Callable[[str], IssueManager] = _manager,
                 clock: Callable[[], datetime] = utc_now) -> None: ...
    def enabled(self, settings: Settings) -> bool: ...   # True
    def poll(self, ctx: PollContext) -> SourceResult: ...
```

`_manager(repo_url) -> IssueManager(repo_url=repo_url)`; managers cached per full name in `self._managers`.

## HOW

- Reads `ctx.snapshot.global_facts.get(FINISHED_BUILDS)` (from `.jenkins`); missing or `value is None` → empty.
- `self._done: set[BuildKey]` — refreshed builds; trimmed to the builds still listed (`self._done &= listed`), so no clock logic.
- Builds are added to `self._done` only when `poll` returns; a `GitHubRateLimitError` re-raises before that (engine pauses, nothing of this run is marked).
- Every other exception per issue: `logger.warning("Quick refresh of %s#%d failed: %s", ...)`, issue skipped, its builds stay unmarked → retried next run.
- One refresh per issue per run even with several finished builds.

## ALGORITHM

```
entries = FINISHED_BUILDS value or (); listed = {bk(e) for e in entries}; self._done &= listed
todo = {e.key: [bks] for e in entries if bk(e) not in self._done and e.key in ctx.active_keys}
for key, bks in todo: ref = ctx.repos.by_full_name(key[0]); skip if None
    try: data = refresh(RepoIdentifier.from_full_name(ref.full_name), manager(ref), key[1])
    except GitHubRateLimitError: raise
    except Exception: warn; continue
    marked |= bks; data None -> removed.add(key) else issues[key] = Fact(data, now); memory[key] = set refreshed_at=now
self._done |= marked; return SourceResult(issues=..., removed_issues=frozenset(removed), memory=...)
```

## DATA

- `SourceResult.issues[key] = Fact(data, now)`, `memory[key] = lambda m: replace(m, refreshed_at=now)`, `removed_issues` for `None`.
- Empty `FINISHED_BUILDS` (first run, baseline) → `SourceResult()` and no refresh call.

## Tests (fake `refresh` callable recording calls; snapshot via `make_snapshot(global_facts={FINISHED_BUILDS: Fact(...)})`)

- first run with no / empty `FINISHED_BUILDS` → no call
- one call per finished build of an active key; inactive key skipped; second run → no call (dedup)
- `None` → key in `removed_issues`
- generic exception → that issue skipped and retried next run; other issues still refreshed
- `GitHubRateLimitError` propagates; the next run refreshes the same builds again (nothing marked)
- a build still listed after a 1 h pause is refreshed once the source runs again
- a build no longer listed leaves `_done` (no growth)
- `test_sources_are_registered` lists `BuildRefreshSource`
