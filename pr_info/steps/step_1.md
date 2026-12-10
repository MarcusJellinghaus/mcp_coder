# Step 1 — `pr_health` source: selection helper and forced run

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md` only.
> TDD: write the tests first, then the code. Run format, mypy, ruff and the targeted
> unit tests (`tests/hub/core/sources/test_pr_health.py`, unit filter from
> `.claude/CLAUDE.md`). One commit.

## Precondition

`mcp_workspace.github_operations.caching.pull_requests.PullRequestCache.load` must
accept the keyword `bypass_prs`, and
`mcp_workspace.github_operations.caching.branches.invalidate_branch_entry` must exist
(check with `get_library_source`). If either is missing, write one line to
`pr_info/.blocked.txt` and stop.

## WHERE

- `src/mcp_coder/mcp_workspace_github.py`
- `src/mcp_coder/hub/core/sources/base.py`
- `src/mcp_coder/hub/core/sources/pr_health.py`
- `tests/hub/core/sources/test_pr_health.py`

## WHAT

### `mcp_workspace_github.py`

Extend the existing import:

```python
from mcp_workspace.github_operations.caching.branches import (
    BranchLookupCache,
    invalidate_branch_entry,
)
```

and add `"invalidate_branch_entry"` to `__all__` next to `"BranchLookupCache"`.

### `sources/base.py`

```python
@dataclass(frozen=True)
class PollContext:
    ...
    full: bool
    forced: frozenset[IssueKey] = frozenset()
```

Docstring: `forced` = keys to re-check now, bypassing cached results.

### `sources/pr_health.py`

```python
def is_assessed(
    key: IssueKey,
    issue: IssueData,
    active_keys: frozenset[IssueKey],
    parents: frozenset[IssueKey],
) -> bool:
    """Return whether the source assesses the issue: active, open, not a parent."""
    return key in active_keys and issue["state"] == "open" and key not in parents
```

`PrHealthSource.poll(ctx)`: same signature. `PrHealthSource._assess_repo(...)`: gets a new
keyword-only `forced: frozenset[IssueKey]`. New private helper:

```python
def _known_prs(self, keys: Iterable[IssueKey]) -> frozenset[int]:
    """Return the PR numbers the memory holds for ``keys``."""
```

Import `invalidate_branch_entry` from `mcp_coder.mcp_workspace_github`.

## HOW

- `poll` selection loop uses `is_assessed` (behaviour unchanged).
- `poll` due check: a key in `ctx.forced` skips the "served from memory" branch.
- `poll` passes `forced=ctx.forced` to `_assess_repo`.
- `_assess_repo` builds the `RepoIdentifier` once, invalidates, then loads the caches.
- Update the module docstring: forced keys are re-assessed with cached results bypassed.

## ALGORITHM

```
poll:
  selected = {key: issue for key in sorted(active) if issue and is_assessed(key, issue, active, parents)}
  for key in selected: served from memory only if key not in ctx.forced and next_due not reached
  _assess_repo(repo, items, names, trusted, now, forced=ctx.forced)

_assess_repo (inside the existing try):
  forced_keys = [key for key, _ in items if key in forced]
  ident = RepoIdentifier.from_repo_url(repo.repo_url); url = ident.https_url
  for key in forced_keys: invalidate_branch_entry(ident, key[1])
  branch_cache = BranchLookupCache.load(...)
  pr_cache = PullRequestCache.load(PullRequestManager(repo_url=url), bypass_prs=self._known_prs(forced_keys))

_known_prs(keys):
  return frozenset(e.fact.value.pr_number for keys with an entry whose value and pr_number are not None)
```

## DATA

- `is_assessed` → `bool`.
- `_known_prs` → `frozenset[int]`, empty without a known PR number (snapshot not forced).
- `poll` result unchanged: `SourceResult(facts=…)`, one `PR` fact per selected key.

## Tests (write first) — `tests/hub/core/sources/test_pr_health.py`

Fixture changes:

- `FakeCacheClass.load(self, manager, *, bypass_prs: frozenset[int] = frozenset())`:
  for the `pr` kind, record `bypass_prs` (e.g. `env.bypass.append((manager.repo_url, bypass_prs))`).
- `fixture_env` monkeypatches `pr_health_module.invalidate_branch_entry` with a fake
  that appends `("branch.invalidate", f"{ident.https_url}#{number}")` (or similar) to
  `env.events`, so its order relative to `branch.load` can be checked. The real
  function must never run in tests (it locks and rewrites the user's cache file).
- `_ctx(...)` gets an optional `forced: set[IssueKey] | None = None` passed to `PollContext`.

New tests:

1. `is_assessed` truth table: active + open + not parent → True; not active, closed,
   parent → False.
2. Forced key is due despite `next_due`: first run with a non-final result (e.g.
   `NON_FINAL["ci_running"]`, `pr_number` 518); second run within `RECHECK` with
   `forced={key}` → assessed again; without `forced` → not assessed.
3. Forced run loads the PR cache with `bypass_prs=frozenset({518})` (PR number from
   memory) and invalidates the branch entry of that issue before `branch.load`.
4. Forced key without a known PR number (first run, or memory holds `NON_FINAL["no_pr"]`)
   → `bypass_prs == frozenset()`, branch entry still invalidated.
5. Two repos, forced key only in one → the other repo's load gets an empty
   `bypass_prs` and no invalidation.
6. Forced key that is not selected (closed issue or not in `active_keys`) → not
   assessed, no invalidation.
7. Normal run (no `forced`) → every PR-cache load gets `bypass_prs == frozenset()`,
   no invalidation (existing behaviour kept).

If `test_pr_health.py` exceeds the file-size limit (`check_file_size`), move the new
tests into `tests/hub/core/sources/test_pr_health_forced.py` and import the fixtures
from a `tests/hub/core/sources/conftest.py`.

## Commit

`feat(hub): pr_health re-checks forced keys bypassing caches`
