# Step 4 — Park gate wired into the cycle; `DispatchRecord` widened

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement **this step only**
> (`pr_info/steps/step_4.md`). TDD: write the tests first, then the code. Run
> `run_format_code`, pylint, mypy and the fast pytest run; all must pass. One commit.

## WHERE

- `src/mcp_coder/workflows/coordinator/cycle.py` — modify
- `tests/workflows/coordinator/test_cycle_park.py` — create
- `tests/cli/commands/coordinator/test_integration.py` — update the fallback assertion
- `docs/coordinator-vscodeclaude.md` — add park-gate subsection

## WHAT

```python
class DispatchRecord(NamedTuple):
    """One dispatch_workflow return or one parked issue, for the hub's log line."""
    kind: Literal["dispatch", "park"]
    repo: str            # repository full name, owner/repo
    issue: int           # issue number
    result: DispatchResult | None  # None for kind "park"

def _collect_work(
    repo_names: list[str],
    force_refresh: bool,
    jenkins_client: JenkinsClient,
    blocked: set[str],
    records: list[DispatchRecord] | None = None,
) -> list[tuple[IssueData, _Repo]]: ...
```

## HOW

- Move `DispatchRecord` above `_collect_work` (it is used in its annotation).
- Imports in `cycle.py`: `get_labels_config_path`, `load_labels_config` from
  `...config.label_config`; `ParkCandidate`, `issues_to_park`, `park_issues` from `.park`.
- `run_dispatch_cycle` passes `records` to `_collect_work`; update its `records`
  docstring: one `DispatchRecord` per parked issue (`kind="park"`, `result=None`, during
  collection) and per `dispatch_workflow` return (`kind="dispatch"`, in dispatch order).
- Update the `_collect_work` docstring (parking per repo with capacity).

## ALGORITHM (inside `_collect_work`)

```
labels_config = load_labels_config(get_labels_config_path())     # once, before the repo loop
per repo with capacity: to_park: list[ParkCandidate] = []
  try: all_issues = get_all_cached_issues(...); eligible = _filter_eligible_issues(all_issues)
  except ...: (unchanged) eligible = get_eligible_issues(issue_manager, parked=to_park)
  else: _log_multiple_status_labels(...); to_park = issues_to_park(all_issues, labels_config); PR-health (unchanged)
  for n in park_issues(repo_name, repo_identifier, issue_manager, to_park, labels_config):
      if records is not None: records.append(DispatchRecord("park", repo_identifier.full_name, n, None))
  (then the existing "Found N eligible issues" / work extend)
```

`issues_to_park` runs once per repo, on the full list, not on the PR-health re-filter.
Busy repos are skipped before any fetch, so they never park.

## DATA

`records` example: `[DispatchRecord("park", "user/repo_a", 7, None), DispatchRecord("dispatch", "user/repo_a", 1, DispatchResult.STARTED)]`.

## Tests (`test_cycle_park.py`, reuse the `env` pattern of `test_cycle.py`: patch
`load_repo_config`, `validate_repo_config`, `get_cache_refresh_minutes`, `IssueManager`,
`IssueBranchManager`, `get_all_cached_issues`, `dispatch_workflow`,
`update_issue_labels_in_cache` in `cycle`; patch `park.update_workflow_label` and
`park.update_issue_labels_in_cache`; `IssueManager.return_value.get_available_labels`
returns the `status-01b` label)

- Cached path: issues `[#7 status-02 blocked_by_open=2, #1 status-05]` → #7 parked
  (helper called once), #1 dispatched; `records` ==
  `[park #7 None, dispatch #1 STARTED]`; `kind` values read.
- Ignore label + open blocker → no `get_available_labels`, no write, no record, not dispatched.
- Fallback path: `get_all_cached_issues` raises `RuntimeError`, patched
  `get_eligible_issues` fills the `parked` sink (side_effect) → issue parked.
- Busy executor job → no park (`get_available_labels` not called).
- Missing `status-01b` label → WARNING, cycle continues, `result.failed is False`, the
  eligible issue still dispatched.
- Park write returns False → `failed is False`, no park record.
- `records=None` → parking still happens (no AttributeError).

`tests/cli/commands/coordinator/test_integration.py`
(`test_execute_coordinator_run_cache_fallback`, ~line 175): the fallback now passes the
sink, so change `mock_get_eligible_issues.assert_called_once_with(mock_issue_mgr)` to
`mock_get_eligible_issues.assert_called_once_with(mock_issue_mgr, parked=[])` (the
fallback's `to_park` list; the patched `get_eligible_issues` leaves it empty).

## Docs (`docs/coordinator-vscodeclaude.md`)

New subsection after "PR-health checks for `status-10:pr-created`":
`### Blocked status-02 issues are parked at status-01b` — an open `status-02` issue
(any label with `promotes_to_when_blocked` in `labels.json`) with an open native blocker
is moved to `status-01b:analysed-awaiting-blocker` by `mcp-coder coordinator`, with one
line `coordinator: <repo> #N has K open blockers → status-01b`; an ignore label wins
(skipped, nothing written); only repos whose executor job has capacity; missing
`status-01b` label (run `gh-tool define-labels`) → WARNING, nothing parked.
