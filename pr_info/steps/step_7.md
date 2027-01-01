# Step 7: remove the direct-fetch fallback

The only behaviour change of this issue.

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_7.md`. Implement step 7
> only, tests first. Run the project's checks until they pass.

## WHERE

- `src/mcp_coder/workflows/coordinator/cycle.py`, `core.py`, `park.py`, `__init__.py`
- `src/mcp_coder/hub/core/warn_once.py`

## WHAT

- Delete `core.get_eligible_issues` (with its `log_level`) and its re-export.
- `cycle._collect_work` keeps its signature.

## HOW

- Read `get_cache_refresh_minutes()` once, before the repo loop. Its `ValueError`
  propagates (CLI exit 1, hub failed cycle); values ≤ 0 already warn and default.
- The `try` covers only `get_all_cached_issues` and the first
  `_filter_eligible_issues`. Label check, park selection, PR health, re-filter and
  alerts follow it (no `else` needed) and propagate errors as before.
- WARNING, fixed wording:
  `Skipping repository %s: reading its issues failed: %s. If this repeats, delete
  the repo's *.issues.json cache file in ~/.mcp_coder/coordinator_cache`
- Remove the imports that become unused (`ParkCandidate`, `issues_to_park` in
  `core.py`).
- Docstrings and comments: `core.py` module docstring and
  `_filter_eligible_issues`; `_collect_work` and its fallback comments; `park.py`
  ("must not import `cycle`: `cycle` imports it"; `core` no longer does).
- `warn_once.py`: rewrite the trade-off: a repo whose issues can't be read is
  skipped, and its WARNING shows once per hub run.

## ALGORITHM (per repo, after the managers)

```
try: all_issues = cached read; eligible = filter(all_issues)
except Exception as e:
    raise_if_rate_limited(e)      # stays first
    log WARNING; continue         # no dispatch, parking, PR health, alerts
checks on all_issues, then the remaining filters as before
```

## DATA

Unchanged; a skipped repo contributes no work items and no records.

## TESTS

New or rewritten:

- `test_commands_pr_health.py`: failing read skips only that repo (other repo
  dispatched, exit 0, WARNING, no PR health); filter `KeyError` skips;
  a re-filter error after an escalation propagates; non-integer
  `cache_refresh_minutes` (`get_cache_refresh_minutes` raising `ValueError`) →
  exit 1, no issue read.
- `test_cycle_park.py`: failing read parks nothing, no records.
- `test_cycle.py`: failing read → no alerts check.
- `test_commands_dispatch_order.py`, `test_integration.py`: fallback tests become
  skip tests.
- `test_core_eligibility.py`: delete `TestGetEligibleIssues`, but keep its "issue
  without a pickup label is excluded" case in `TestFilterEligibleIssues`.

Delete: `test_fallback_fetch_is_gated` (`test_commands_trust_gate.py`),
`test_fallback_fetch_raw_rate_limit_exits_0` (`test_commands.py`),
`test_no_error_on_cache_fallback` (`test_commands_pr_health.py`).

Remove every remaining `get_eligible_issues` patch and fixture key (search the
text; also `test_commands_capacity_gate.py`).

- Slow / integration: none.
