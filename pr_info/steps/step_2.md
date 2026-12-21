# Step 2 — Epic mode survives Jenkins outages

## LLM prompt

> Read `pr_info/steps/summary.md` (design points 1 and 2) and this file
> (`pr_info/steps/step_2.md`); the contract rows are in `docs/hub/watch-contract.md` (WX-43,
> WX-47, WC-83 and the new outage rows). Write the tests first, then change
> `src/mcp_coder/hub/core/watch/epic_watch.py` and `options.py`. Modes `issue`, `issues` and
> `all` must keep their behaviour (`RESULT: jenkins-error` stays there). One commit.

## WHERE

- `src/mcp_coder/hub/core/watch/options.py` — new constant `LISTING_FRESH`.
- `src/mcp_coder/hub/core/watch/epic_watch.py` — `step`, new `_jenkins_lines` override,
  new `_listing_fresh`, guard in `_row_event`.
- Tests: `tests/hub/core/watch/test_scenarios_epic_end.py` (rewrite WC-83, add outage rows).

## WHAT

```python
# options.py
LISTING_FRESH = timedelta(minutes=2)
"""Epic mode: ``stuck`` / ``waiting`` only while the build listing is younger than this."""

# epic_watch.py (EpicWatch)
def _jenkins_lines(self, out: Out, jenkins: JenkinsState | None, error: str | None) -> StepOutput | None:
    """Epic mode: ``jenkins-down`` once after the window, ``jenkins-back`` once after it; never ends."""

def _listing_fresh(self, snapshot: HubSnapshot, now: datetime) -> bool:
    """Return whether Jenkins is good and ``BUILD_LIST`` was fetched within ``LISTING_FRESH``."""

def _track_freshness(self, snapshot: HubSnapshot | None, now: datetime) -> None:
    """Record the first fresh listing after a stale spell in ``_fresh_since``."""
```

New attributes in `EpicWatch.__init__`: `self._jenkins_down = False`, `self._stale = False`,
`self._fresh_since: datetime | None = None`.

## HOW

- `Watch.step` already calls `self._jenkins_lines(...)` before the start-gate check, so the
  override prints `jenkins-down` also before the gate opens.
- `EpicWatch.step` (quiet line): drop the `or not self._state.started` condition; set
  `self._said_at = now` on the first step when it is `None`, so the quiet line also prints before
  the start.
- `_row_event` returns at once when `not self._listing_fresh(snapshot, out.now)` — no `stuck`,
  no `waiting:` line, no `EVENT: waiting` from stale data.
- Time without a fresh listing does not count towards the wait. `EpicWatch.step` calls
  `_track_freshness(snapshot, now)` once per step: a step without a fresh listing sets
  `self._stale = True`; the first step with a fresh listing after that sets
  `self._fresh_since = <that BUILD_LIST fact's fetched_at>` and `self._stale = False`. In
  `_row_event`, after `wait_start(...)`, the wait start is raised to `self._fresh_since` when both
  are set (`es.wait_from = since = max(since, self._fresh_since)`), so an outage or a sleep restarts
  every entry's wait at the first fresh listing after it. `wait_from` still only rises.
- `jenkins_state` (`state.py`) and `BUILD_LIST` (`sources/jenkins.py`) are reused; `Fact.fetched_at`
  is the listing time.

## ALGORITHM

```
_jenkins_lines(out, jenkins, error):
    if jenkins == "good":
        state.jenkins_error_since = None
        if self._jenkins_down: self._jenkins_down = False; out.say("jenkins-back")
        return None
    if jenkins != "failed": return None
    if state.jenkins_error_since is None: state.jenkins_error_since = out.now; out.say(f"Jenkins error: {error}"); return None
    if not self._jenkins_down and out.now - state.jenkins_error_since >= JENKINS_ERROR_WINDOW:
        self._jenkins_down = True; out.say(f"jenkins-down: {error}")
    return None

_listing_fresh(snapshot, now):
    state, _ = jenkins_state(snapshot); fact = snapshot.global_facts.get(BUILD_LIST)
    return state == "good" and fact is not None and fact.fetched_at is not None and now - fact.fetched_at <= LISTING_FRESH

_track_freshness(snapshot, now):                 # first thing in EpicWatch.step
    if snapshot is None: return
    if not self._listing_fresh(snapshot, now): self._stale = True; return
    if self._stale: self._stale = False; self._fresh_since = snapshot.global_facts[BUILD_LIST].fetched_at

_row_event (waiting part):
    since = wait_start(es.wait_from, es.first_seen, own)
    if since is not None and self._fresh_since is not None: since = max(since, self._fresh_since)
    es.wait_from = since
```

## Tests (write first)

In `tests/hub/core/watch/test_scenarios_epic_end.py`:

1. `test_wc83_jenkins_outage_does_not_end_the_epic_watch` (replaces
   `test_wc83_jenkins_error_ends_the_epic_watch`): 43 running at start; `jenkins.error = "down"`;
   run 10 min with `run_for` (no exit); then `jenkins.error = None`; advance until `jenkins-back`.
   Lines after `RUNNING_43_START`: `Jenkins error: down`, `jenkins-down: down`, `jenkins-back`;
   `exit_code is None`; no `RESULT:`.
2. `test_jenkins_down_at_start_keeps_the_follower_alive`: `jenkins.error = "down"` before
   `start()`; run 60 min with 5-min steps: `jenkins-down: down` once and at least one
   `still watching` line; no line gap above `QUIET_LINE_AFTER`; no exit.
3. `test_no_waiting_event_from_a_stale_listing` (sleep): setting of WC-75 (43 at
   `status-08:ready-pr`, nothing running or queued), start and let the `waiting:` line print but
   not yet the event; then advance the clock by 1 h **without** ticking the engine
   (`harness.clock.advance(...)`, then `harness.watch.step(harness.recorder.last, harness.clock())`):
   that output has no `EVENT: waiting`. After a normal `harness.advance()` (fresh listing) there is
   still no `EVENT: waiting`: the wait restarts at that listing. The event prints once, only after
   `--idle` more from the first fresh listing after the wake (advance in 1-min steps; assert the
   time of the single `EVENT: waiting`).
4. `test_no_stuck_during_an_outage`: 43 at `status-06:implementing`, no build; Jenkins fails from
   start+1 min for 10 min: no `EVENT: stuck` while it fails.
5. `test_no_waiting_event_at_jenkins_back`: setting of WC-75 (43 at `status-08:ready-pr`, nothing
   running or queued), `idle` shorter than the outage (e.g. 5 min, so without the fix the wait
   would be due at recovery); Jenkins fails from start+1 min for 10 min, then recovers. The step
   that prints `jenkins-back` and the steps up to `idle` after the first fresh listing print no
   `EVENT: waiting`; it prints once after that.
6. Mode-`issues` regression stays covered by the existing `RESULT: jenkins-error` tests (unchanged).

Keep `test_follower_regexes_match_the_watch_lines` passing (new lines go through `out.say`, i.e.
`stamped`).

## DATA

No new data structures; `jenkins-down` / `jenkins-back` are plain stamped stdout lines.
