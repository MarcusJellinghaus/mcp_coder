# Step 1: decide `stuck`, `waiting:` and `idle` only from a fresh build list

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_1.md`. Implement step 1
> only, tests first. Keep the changes minimal. Run the project's checks as its rules
> require.

## WHERE

- `src/mcp_coder/hub/core/watch/`: `state.py`, `epic_watch.py`, `step.py`, `options.py`
- `tests/hub/core/watch/`: `harness.py`, `test_scenarios_issue.py`,
  `test_scenarios_issues.py`, `test_scenarios_all.py`
- `docs/hub/watch-contract.md`, `docs/cli-reference.md`

## WHAT

`state.py`, moved from `EpicWatch._listing_fresh` with the same body:

```python
def listing_fresh(snapshot: HubSnapshot, now: datetime) -> bool:
```

`harness.py`, on `WatchHarness`:

```python
def freeze_list(self) -> None:  # the watch keeps seeing the current listing's fetched_at
def thaw_list(self) -> None:    # the watch sees the engine's snapshot again
```

## HOW

- `state.py` imports `BUILD_LIST` from `..sources.jenkins` and `LISTING_FRESH` from
  `.options`.
- `epic_watch.py`: both callers (`_track_freshness`, `_row_event`) use
  `listing_fresh`; delete the method and the unused `LISTING_FRESH` import. The file
  is close to the size limit, so add nothing to it.
- `step.py`: `Watch._results` imports `listing_fresh` from `.state`. `_row_checks`
  in `checks.py` is not changed.
- `harness.py`: `freeze_list` stores the `fetched_at` of `BUILD_LIST` in
  `self.recorder.last`. While it is set, `_feed` passes the watch a copy of the
  snapshot (`dataclasses.replace`) whose `BUILD_LIST` fact has that `fetched_at`.
  Labels and the mismatch cell keep updating, as with a hung Jenkins poll.

## ALGORITHM

In `Watch._results`, after the `problems` / `turns` returns:

```
fresh = listing_fresh(snapshot, out.now)
if not fresh or any build runs: idle_anchor = out.now
checks = [_running_checks, _label_results] + ([_row_checks] if fresh)
return the first result of checks
then _failure_labels, then _idle (unchanged)
```

## DATA

`listing_fresh` returns `bool`. No new state.

## TESTS

Write first. A frozen list is still fresh for 2 min, so advance 3 min before the
change under test.

- `test_scenarios_issue.py`
  - WC-115, wake-up: pickup label, no build; freeze, `advance(30 * MINUTE)` → no
    result. Then `thaw_list` → `RESULT: idle` 20 min after the last old step.
  - WC-117: `status-10:pr-created`; frozen for longer than `IDLE_MINUTES` → no
    `your-turn`; after `thaw_list` it comes.
- `test_scenarios_issues.py`
  - WC-116: entry 43's `implement` build runs; freeze, set its label to
    `status-07:code-review` (and a pickup label on entry 12) → over 10 min no
    `stuck` and no `waiting:` line; after `thaw_list`, `RESULT: stuck 43 …`.
- `test_scenarios_all.py`
  - WC-118: mode `all`, no build running; no `idle` while frozen longer than
    `--idle`. Also a Jenkins outage shorter than 5 min restarts the idle time.

Slow or integration tests: none.

The existing epic scenarios must pass unchanged.

## Docs

- `watch-contract.md`
  - `--idle` options row: the idle time restarts while the build list is not fresh
    (non-epic modes), also after a short Jenkins outage.
  - `LISTING_FRESH` timer row: applies to all modes; keep the epic wait restart
    marked as epic only.
  - New row WX-49 (non-epic modes); WX-47 stays as it is.
  - Scenario rows WC-115 to WC-118 in their mode's section, modelled on WC-101.
- `cli-reference.md`, `--idle`: one sentence on the restart.
- `options.py`: the `LISTING_FRESH` docstring no longer says epic mode only.
