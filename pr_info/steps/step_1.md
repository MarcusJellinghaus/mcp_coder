# Step 1 — `IssueCacheSource`: `keys` and `launch_preview` switches

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_1.md`)
test-first: write the tests below, then change `IssueCacheSource`. Defaults must keep
today's behaviour; the existing tests in `tests/hub/core/sources/test_issue_cache.py` must
pass unchanged. One commit.

## WHERE

- `src/mcp_coder/hub/core/sources/issue_cache.py`
- New: `tests/hub/core/sources/test_issue_cache_watch.py`

## WHAT

```python
class IssueCacheSource:
    def __init__(
        self,
        *,
        keys: Callable[[], frozenset[IssueKey]] | None = None,
        launch_preview: bool = True,
    ) -> None: ...
```

- `keys`: the watched keys, read on every poll; `None` = no watched keys (today).
- `launch_preview=False`: no `LAUNCH_PREVIEW` global fact.

## HOW

- `IssueCacheSource()` (no arguments) stays as registered in `sources/__init__.py`.
- In `poll`, per shown repo, extend the numbers passed as `extra_issues` with the watched
  numbers of that repo (repo compared casefolded); keep the existing order and add only
  numbers not already listed, so default calls are byte-for-byte unchanged.
- Add `self._launch_preview` to the existing preview condition.
- Update the class / `poll` docstrings (watched keys are fetched even when closed, so a
  closed watched issue survives a full refresh).
- Keep `poll` within the C901 limit of 15; if it trips, move the preview block into a
  module-level helper.

## ALGORITHM

```
watched = self._keys() if self._keys is not None else frozenset()
for ref in shown:
    numbers = _shown_closed_or_active(ctx, wanted)
    numbers += [n for (repo, n) in sorted(watched)
                if repo.casefold() == wanted and n not in numbers]
    ... build_cached_issues_by_repo(..., extra_issues={ref.full_name: numbers} if numbers else None)
if self._launch_preview and sessions_ok and not _sessions_in_error(ctx.snapshot): build preview
```

## DATA

`SourceResult` unchanged in shape; with `launch_preview=False`, `global_facts` holds only `ME`.

## Tests (`test_issue_cache_watch.py`)

Reuse the `G2` fake, `fixture_g2`, `_ctx` and `_issues` from `test_issue_cache.py`
(import them, as `test_pr_health_unknown_recheck.py` does with `test_pr_health`).

- Watched key of repo `a` is passed in `extra_issues` on the first poll (empty snapshot),
  merged with no duplicates when it is also a closed scope row; no watched key of repo
  `b` → `extra_issues` for `b` is `None`.
- Closed watched issue stays after a full refresh: `full=True`, `G2.cached` returns the
  closed issue for the watched number → it is in `result.issues`.
- `keys` is read on every poll (change the returned set between two polls).
- `launch_preview=False` → no `LAUNCH_PREVIEW` in `global_facts`, `ME` still there, and
  `build_eligible_issues_with_branch_check` is not called.
