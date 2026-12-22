# Step 1 — Split `_run_cycle` (extract function, behaviour unchanged)

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md`: extract two helpers from `_run_cycle` in `src/mcp_coder/workflows/coordinator/cycle.py` and remove its `noqa: C901`. Behaviour and tests stay unchanged. One commit.

## WHERE

- `src/mcp_coder/workflows/coordinator/cycle.py` (only this file)

## WHAT

```python
def _workflow_label(issue: IssueData) -> str | None:
    """Return the issue's first label that is a key of WORKFLOW_MAPPING, or None."""

def _dispatch_one(
    issue: IssueData,
    repo: _Repo,
    current_label: str,
    jenkins_client: JenkinsClient,
    log_level: str,
    records: list[DispatchRecord] | None,
) -> DispatchResult | None:
    """Dispatch one issue, record it and update the label cache.

    Returns the DispatchResult, or None when the dispatch raised (logged).
    A rate limit in the dispatch or the cache update propagates.
    """
```

## HOW

- Both helpers sit in `cycle.py`, directly above `_run_cycle`. No new imports.
- `_run_cycle` loop after the change:
  - stop check, blocked check (unchanged);
  - `current_label = _workflow_label(issue)`; `None` → the existing `logger.error(... has no workflow label, skipping)` and `continue` (the log stays in the loop);
  - pending re-check, trust gate (unchanged, outside any `try`);
  - `result = _dispatch_one(...)`, then the state handling below.
- Remove `# noqa: C901  # complexity baseline, #1891` from `_run_cycle`.

## ALGORITHM

```
_dispatch_one:
  try:
    result = dispatch_workflow(...)            # same keyword arguments as today
    append DispatchRecord("dispatch", ...) if records is not None
    if result is STARTED_LABEL_RATE_LIMITED: return result     # no cache update
    try update_issue_labels_in_cache(..., old_label=current_label, new_label=WORKFLOW_MAPPING[current_label]["next_label"])
    except: raise_if_rate_limited; logger.warning("Cache update failed ...")
    return result                                # NOT_STARTED also updated the cache
  except Exception as e: raise_if_rate_limited(e); logger.error("Failed processing issue #N: e"); return None

_run_cycle loop:
  result = _dispatch_one(...)
  if result is None or result is STARTED_LABEL_RATE_LIMITED: failed = True; pending = repo; break
  if result is STARTED: pending = repo; started += 1
```

## DATA

- `_dispatch_one` returns `DispatchResult | None`; `None` only when the dispatch raised (not a rate limit).
- `DispatchCycleResult` unchanged.

## Constraints (pinned by existing tests)

- Rate limit during dispatch or cache update propagates out of the cycle; the `finally: _log_skipped_issues(skipped)` in `_run_cycle` still runs.
- `NOT_STARTED` still updates the label cache (`test_not_started_still_updates_cache_and_continues`).
- `STARTED_LABEL_RATE_LIMITED` is recorded but skips the cache update.
- After a raised dispatch, `pending` is the repo (a job may have started).
- Log messages keep their exact text and logger.
- Keep docstrings short: the file must stay below 750 lines.

## TESTS

- No test changes. Run `tests/workflows/coordinator/` and `tests/cli/commands/coordinator/` (together they cover every statement of `_run_cycle`).
- Slow / integration tests: none.
