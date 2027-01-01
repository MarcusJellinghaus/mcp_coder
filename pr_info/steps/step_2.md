# Step 2: report a build list that stays old

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_2.md`. Step 1 is done.
> Implement step 2 only, tests first. Keep the changes minimal. Run the project's
> checks as its rules require.

## WHERE

- `src/mcp_coder/hub/core/watch/`: `state.py`, `checks.py`, `step.py`, `options.py`
- `tests/hub/core/watch/test_scenarios_issue.py`, `tests/utils/test_watch_follow.py`
- `docs/hub/watch-contract.md`, `.claude/skills/jenkins_watch/SKILL.md`,
  `.claude/skills/epic_run/watch_list_mode.md`

## WHAT

`state.py`, on `WatchState`:

```python
old_list_since: datetime | None = None  # first step that saw the old list
old_list_said: bool = False             # the "is old" line printed
```

`checks.py`, on `WatchChecks`:

```python
def _check_listing(self, out: Out, snapshot: HubSnapshot) -> bool:
```

## HOW

- `checks.py` imports `listing_fresh` from `.state`, `listed` from `.lines` and
  `JENKINS_ERROR_WINDOW` from `.options`.
- `step.py`: at the top of `Watch._results`, `fresh = self._check_listing(out, snapshot)`
  replaces the direct `listing_fresh` call, so the line precedes any result.
- `EpicWatch` overrides `_results`: no change there.
- A Jenkins outage of 5 min ends in `jenkins-error` before `_results`; no special
  case.

## ALGORITHM

```
if listing_fresh(snapshot, out.now):
    if old_list_said: say "Jenkins build list is fresh again: listed HH:MM:SS"
    old_list_since, old_list_said = None, False; return True
old_list_since = old_list_since or out.now
if not old_list_said and out.now - old_list_since >= JENKINS_ERROR_WINDOW:
    say "Jenkins build list is old: listed HH:MM:SS"; old_list_said = True
return False
```

The time is `state.listed_at`: `listed(state.listed_at).removeprefix("; ")`.

## DATA

Returns `True` while the list is fresh. Count from `old_list_since`, not from the
list's age, so no line prints right after the computer wakes.

## TESTS

Write first.

- `test_scenarios_issue.py`, WC-119, using `freeze_list` / `thaw_list`:
  - no line on the first old step, also after a 30-min gap;
  - one `is old` line 5 min after the first old step, no second one, the watch goes on;
  - one `is fresh again` line after `thaw_list`;
  - neither line matches `watch_follow.NOISE` (check the raw `harness.out`).
- `test_watch_follow.py`: add both lines to `_SHOWN`.

Slow or integration tests: none.

## Docs

- `watch-contract.md`: two rows in "Line formats", the old-list use in the Jenkins
  error window timer row, extend WX-49, scenario row WC-119.
- `jenkins_watch/SKILL.md` (step 1 text, by the `jenkins-error` sentence): what the
  two lines mean; the watch goes on and `stuck` / `waiting:` / `idle` wait for a
  fresh list.
- `watch_list_mode.md`, "Notes" table: `Jenkins build list is old: …` → report, the
  watch goes on; `… fresh again: …` → nothing.
- Docstrings: `checks.py` and `step.py` module docstrings (output order), and
  `JENKINS_ERROR_WINDOW` in `options.py`.
