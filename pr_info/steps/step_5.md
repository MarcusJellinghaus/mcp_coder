# Step 5 — Repo registry loader and the `issue_cache` source

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_5.md`), plus issue #1569's "Repo registry", "`issue_cache`" bullets and the Constraints "Registry errors", "Repo names", "`me` lookup", "One cache writer until MW2". Steps 1–4 are merged. Implement step 5 only, test first; every G2 / mcp-workspace call is monkeypatched in the unit tests (no network, no real config). In this same step, add `vulture_whitelist.py` entries for every field and protocol slot added here but not yet used. Run pylint, pytest (fast unit run), mypy, lint-imports and vulture; format; one commit.

## Precondition

`mcp_coder.workflows.vscodeclaude.cycle.build_cached_issues_by_repo(repo_names, sessions=None, force_refresh=False)`, `mcp_coder.workflows.vscodeclaude.issues.build_eligible_issues_with_branch_check(repo_names, cached_issues_by_repo=None)`, `mcp_coder.workflows.vscodeclaude.issues.find_untrusted_launch_keys(eligible_issues, sessions, issues_without_branch, repo_filter)` and `mcp_coder.workflows.vscodeclaude.sessions.load_sessions_strict()` must exist with these parameters. If one is missing or differs, write one line naming it to `pr_info/.blocked.txt` and stop.

## WHERE

- Extend: `src/mcp_coder/hub/core/repos.py` (`load_registry`, `RegistryLoader`)
- Extend: `src/mcp_coder/hub/core/sources/issue_cache.py` (`IssueCacheSource`), `sources/__init__.py` (`SOURCES = [IssueCacheSource()]`)
- Extend: `src/mcp_coder/hub/core/app.py` (`registry_provider=None` → `RegistryLoader().current`; an explicit `registry_provider` still wins)
- Tests (under `tests/hub/core/`, mirroring the source tree; `__init__.py` in `tests/hub/core/sources/`): `test_repos.py` (extend), `sources/test_issue_cache.py`, `test_engine_registry.py`

## WHAT

### `repos.py`

```python
def load_registry() -> RepoRegistry
    # raises ValueError when config.toml is unparseable (no section names → engine-level error)

class RegistryLoader:
    def __init__(self) -> None
    def current(self) -> tuple[RepoRegistry, str | None]     # (registry, engine-level config error)
```
`current()` looks the config path up at call time (`user_config.get_config_file_path()` through the module, not a default argument bound at import), so a monkeypatched `get_config_file_path` changes both the mtime check and what `load_config` reads.

**Hermetic `build_engine` tests:** from this step on, `build_engine` without `registry_provider` reads `config.toml`. The step 3 front-end independence test and the step 4 log-handler test pass `registry_provider` (or monkeypatch `get_config_file_path` to a temporary `config.toml`), so no unit test reads the user's real `~/.mcp_coder/config.toml`; check both still do after wiring the loader in.

### `sources/issue_cache.py`

```python
class IssueCacheSource:
    name = "issue_cache"; cost: Literal["github"] = "github"; interval = timedelta(minutes=3); after: tuple[str, ...] = ()
    def enabled(self, settings: Settings) -> bool          # True; Show is applied per repo inside poll
    def poll(self, ctx: PollContext) -> SourceResult

def _read_sessions() -> tuple[list[VSCodeClaudeSession], bool]   # load_sessions_strict; (OSError, ValueError) → ([], False)
def _username() -> str | None                                    # like assessment._github_username
def _sessions_in_error(snapshot: HubSnapshot) -> bool            # sources["sessions"].last_error is not None
```

## HOW

- Imports: `load_config`, `get_config_values` from `mcp_coder.utils.user_config`, and the module itself (`from mcp_coder.utils import user_config`) for the call-time `user_config.get_config_file_path()`; `RepoIdentifier`, `get_issue_cache_last_checked`, `get_authenticated_username` from `mcp_coder.mcp_workspace_github`; `raise_if_rate_limited` from `mcp_coder.workflow_utils.rate_limit`; `build_cached_issues_by_repo` from `mcp_coder.workflows.vscodeclaude.cycle`; `build_eligible_issues_with_branch_check`, `find_untrusted_launch_keys` from `mcp_coder.workflows.vscodeclaude.issues` (the package `__init__` does not export them); `load_sessions_strict` from `mcp_coder.workflows.vscodeclaude.sessions`.
- The engine calls `registry()` on every `tick()` (one `stat`); `RegistryLoader` re-reads only when the mtime changed. `HubSnapshot.config_error` carries the engine-level error.
- A rate limit raised anywhere in `poll` propagates: the engine treats it as a failing run and pauses (step 4). Caches already written for earlier repos are picked up by the next run (stated behaviour, no mechanism).
- This source is the only writer of the shared issue cache (through `build_cached_issues_by_repo`).

## ALGORITHM

`load_registry`:
```
repos = load_config().get("coordinator", {}).get("repos", {})          # ValueError propagates
for order, name in enumerate(repos):
    try: v = get_config_values([(f"coordinator.repos.{name}", k, None) for k in (repo_url, executor_job_path, auto_merge, update_issue_labels, post_issue_comments)])
         url missing/empty → ValueError("repo_url missing"); full = RepoIdentifier.from_repo_url(url).full_name
         refs.append(RepoRef(name, full, url, job_path or None, order, auto_merge is True, update_issue_labels is not False, post_issue_comments is not False))
    except ValueError as exc: errors[name] = str(exc)
```

`RegistryLoader.current`:
```
path = user_config.get_config_file_path()               # looked up per call
mtime = path.stat().st_mtime if path.exists() else None
if mtime == self._mtime and self._loaded: return self._registry, self._error
try: self._registry = load_registry(); self._error = None
except ValueError as exc: self._error = str(exc)        # previous registry stays (empty at start)
self._mtime = mtime; self._loaded = True; return self._registry, self._error
```

`IssueCacheSource.poll`:
```
shown = [ref for ref in ctx.repos.refs if ctx.settings.get(f"repos.{ref.name}.show")]
sessions, sessions_ok = _read_sessions(); me = _username(); now = datetime.now(UTC)
for ref in shown:                                   # one build_cached_issues_by_repo call per shown repo
    cached, failed = build_cached_issues_by_repo([ref.name], sessions if sessions_ok else None, force_refresh=ctx.full)
    hit = value of `cached` whose key casefolds to ref.full_name
    hit → read_at = get_issue_cache_last_checked(RepoIdentifier.from_full_name(ref.full_name)) or now
          issues[(ref.full_name, n)] = Fact(issue, read_at); repo_fetched[ref.name] = read_at; cached_ok[ref.full_name] = hit
    ref.full_name casefold in failed → repo_errors[ref.name] = "issue cache build failed"
    else → repo_errors[ref.name] = "repo config could not be loaded"
global_facts = {ME: Fact(me, now)}
if sessions_ok and not _sessions_in_error(ctx.snapshot):
    eligible, needs_branch = build_eligible_issues_with_branch_check([r.name for r in shown if r.full_name in cached_ok], cached_ok)
    untrusted = find_untrusted_launch_keys(eligible, sessions, needs_branch, repo_filter=None)
    global_facts[LAUNCH_PREVIEW] = Fact(LaunchPreview(tuple(eligible), frozenset(needs_branch), frozenset(untrusted)), now)
return SourceResult(issues=issues, repo_fetched=repo_fetched, repo_errors=repo_errors, global_facts=global_facts)
```
Omitting `LAUNCH_PREVIEW` keeps its previous value (source global facts are updated, not replaced — step 3).

`_username`:
```
try: return get_authenticated_username()
except ValueError as exc: raise_if_rate_limited(exc); return None
```

## DATA

- Issue keys use the registry spelling `(ref.full_name, number)`; `fetched_at` = the repo's `last_checked`.
- `SourceResult.repo_fetched[ref.name]` = `last_checked` → `RepoState.last_fetched`.

## Tests (write first; paths relative to `tests/hub/core/`)

- `test_repos.py` (tmp `config.toml`, monkeypatch `mcp_coder.utils.user_config.get_config_file_path`): two good repos in section order with flags (`auto_merge` unset → False, `update_issue_labels` unset → True); repo without `repo_url` → `errors[name]`, no `RepoRef`, the other repo unaffected; `auto_merge = "yes"` → error, no `RepoRef`; `executor_job_path` missing → `None`, no error; unparseable TOML → `ValueError`; `RegistryLoader` (same monkeypatched `get_config_file_path`): unchanged mtime → no reload (count calls); changed file → rebuild; unparseable at start → empty registry + error; good then unparseable → previous registry stays + error.
- `sources/test_issue_cache.py` (monkeypatch the functions in the `issue_cache` module namespace): `build_cached_issues_by_repo` called once per shown repo with `[ref.name]` and `force_refresh=ctx.full`; Show off → repo not called; a repo in `failed_repos` → `repo_errors`, other repo's issues returned; a repo in neither → `repo_errors` ("repo config could not be loaded"); keys canonical when `cached` spells the repo in another case; `fetched_at` from `get_issue_cache_last_checked`; `ME` = username, `None` on `ValueError`, rate-limit `ValueError` → `GitHubRateLimitError` raised; sessions read error → `additional_issues` skipped (`sessions=None`) and no `LAUNCH_PREVIEW`; `sessions` source in error (snapshot `SourceState.last_error`) → no `LAUNCH_PREVIEW`; `build_eligible_issues_with_branch_check` receives only repos present in `cached`; `find_untrusted_launch_keys` gets `repo_filter=None`.
- `test_engine_registry.py` (engine with a fake `IssueCacheSource`-like source and a fake `registry` callable): `HubSnapshot.config_error` set and the engine keeps running; a repo with a registry error shows `RepoState.error`, has no rows and is not passed to the source; after a `repo_errors` result the repo's rows keep their issues with `Fact.error` and `RepoState.error`; `LAUNCH_PREVIEW` keeps its previous value when a later run omits it.
