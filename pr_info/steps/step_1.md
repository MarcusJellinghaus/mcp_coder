# Step 1 — Hold back `nothing-left` until it is confirmed

## LLM prompt

> Read `pr_info/steps/summary.md` (section 1 and "Architectural / design changes") and this file. Implement Step 1 only: write the tests below first, then change `EpicWatch` so `EVENT: nothing-left` is sent only after it has held for `NOTHING_LEFT_HOLD` (2 min) and every watched repo has a newer successful read. Update the watch contract as listed. One commit; all checks pass.

## WHERE

- `src/mcp_coder/hub/core/watch/epic_watch.py`
- `tests/hub/core/watch/test_scenarios_epic_run.py` (new tests)
- `tests/hub/core/watch/test_scenarios_epic.py` (`test_wc79_one_event_per_state`)
- `docs/hub/watch-contract.md`

## WHAT

In `epic_watch.py`:

```python
NOTHING_LEFT_HOLD = timedelta(minutes=2)
"""How long ``nothing-left`` must hold, and be confirmed by a newer read, before it is sent."""

class EpicWatch(Watch):
    def __init__(...):
        ...
        self._nothing_left_since: datetime | None = None
        """When the plan first showed nothing left in the current spell; ``None``: work pending."""

    def _nothing_left_confirmed(self, snapshot: HubSnapshot, now: datetime) -> bool:
        """Return whether nothing-left held for NOTHING_LEFT_HOLD and every watched repo was read since."""
```

`_decision_events(out, snapshot)` keeps its signature.

## HOW

- `_decision_events` is the only caller. It runs both after the start (`_results`) and before it (`_before_start`), so the hold covers both paths, including a new watcher's re-send.
- Use `self._watched_repos()` (from `base.py`) and `snapshot.repos[name].last_fetched` / `.error`, as `_gate_ready` does.
- `_sent` handling is unchanged. While the event is held, the epic key is not in `pending`, so `_sent[epic]` is cleared as today. Once released it stays due for the whole spell, so the existing state check sends it only once per state.
- `_write_status(result)` still runs on every call (`status.md` is not held).
- Module docstring: add one sentence saying `nothing-left` waits for `NOTHING_LEFT_HOLD` and a newer successful read of every watched repo.

## ALGORITHM

```
in _decision_events, after result = plan(...):
    if result.waiting is None:            self._nothing_left_since = None
    elif self._nothing_left_since is None: self._nothing_left_since = out.now
    if result.waiting is not None and self._nothing_left_confirmed(snapshot, out.now):
        append the NOTHING_LEFT decision to pending (as today)

_nothing_left_confirmed: since = self._nothing_left_since
    return now - since >= NOTHING_LEFT_HOLD and every watched repo r has
           r is not None, r.error is None, r.last_fetched is not None, r.last_fetched > since
```

## DATA

- One new `datetime | None` field. No new types.
- Output lines are unchanged apart from when `nothing-left` prints.

## TESTS (write first)

In `tests/hub/core/watch/test_scenarios_epic_run.py`. Use the existing helpers (`_start`, `run_for`, `set_epic`, `event`, `ts`). The harness's issue cache stamps `last_fetched` with the fake clock; `harness.cache.clock = FakeClock(harness.clock())` freezes it ("no new read", as in `test_scenarios_start.py`).

The issue-cache source reads every 70 s (`IssueCacheSource.interval`), so a fixed 1-min advance may miss a read. Tests 1 and 2 therefore wait until the race read is seen before they move on. Each must fail on the code before this step (today it prints `nothing-left` on that read).

1. `test_wc114_no_nothing_left_during_a_label_change`:
   - epic with 43 only, 43 at `IMPL`; start;
   - `set_issue(43, [])`, then advance in small steps (e.g. 5 s, `harness.advance`) until `harness.watch._nothing_left_since is not None`: the first read that sees the gap has happened. Don't wait for `43 label: none`: that line prints only on the second gap read in a row (WC-19), when the gap has lasted about 2 min and the event is rightly due;
   - right after it, 43 at a bot label (e.g. `status-03:planning`);
   - `run_for(LONG)` → no line contains `nothing-left`.
2. `test_wc114_no_nothing_left_while_a_closed_blockers_count_lags`:
   - epic with 43 and 44; 43 at `AWAITING` with `blocked_by=[(MCP_CODER, 44, "open")]`; 44 at `IMPL`; start;
   - 44 closed while 43 keeps `blocked_by_open=1` (its ref to 44 may say `closed`); `harness.wait_for("EVENT: done 44", LONG)`: a read has seen that state;
   - right after it, 43 with `blocked_by_open=0`;
   - the `EVENT:` lines contain `final-round 43` and no `nothing-left`.
3. `test_wc114_nothing_left_waits_for_the_hold_and_a_newer_read`:
   - epic with 43 and 44 at `PLAN_REVIEW`;
   - freeze the cache clock before the first step that can show nothing left: `harness.cache.clock = FakeClock(START)` before `_start`, so every read is stamped `START` and none is newer than the first sighting;
   - if the start gate then does not open, freeze right after `_start` instead and assert that the first sighting is the `watching` step (`harness.watch._nothing_left_since == harness.clock()`), so the 2-min timing below holds;
   - advance 5 min → no `nothing-left`;
   - unfreeze (`harness.cache.clock = harness.clock`) → `nothing-left 43,44` comes at the next read;
   - also assert it never comes within 2 min of the first step that showed nothing left.

Change `test_wc79_one_event_per_state` in `test_scenarios_epic.py`: the first `event("nothing-left 43")` goes, because the next read already shows 43 at `IMPL`. Expected lines:

```
43 label: IMPL / watching 43; 0 builds known / 43 label: PLAN_REVIEW / 43 next: … /
your-turn 43 PLAN_REVIEW / 43 label: IMPL / 43 label: PLAN_REVIEW / nothing-left 43
```

If `run_for(harness, 2 * step, step)` ends before the release, lengthen it.

Re-run every epic scenario test (`tests/hub/core/watch/test_scenarios_epic*.py`). Where the only difference is `nothing-left` arriving later, update the expectation (e.g. `test_wc71_*` and the WC-71 test in `test_scenarios_epic.py`, `test_wc71_log_label_then_read_gives_an_event`). Any other change in output is a bug in this step.

Slow / integration tests: none. These are unit tests of the harness.

## Docs — `docs/hub/watch-contract.md`

- Constants table: row `NOTHING_LEFT_HOLD` | 2 min | "Epic mode: `nothing-left` is sent only after it held this long and every watched repo has a successful read newer than its first sighting (WX-48)".
- Decision events table, `nothing-left` row: append "Sent only after `NOTHING_LEFT_HOLD` and a newer successful read of every watched repo; work again before then → nothing (WX-48)".
- New WX-48 row (after WX-47):
  - Old: `nothing-left` on the first read that shows nothing left.
  - New: held until 2 min have passed and a newer successful read of every watched repo still shows it; `status.md` not held; other events unchanged.
  - Why: label swap and lagging blocker count gave false events in #1993; a low GitHub budget reads only every 2–5 min.
  - Status: accepted.
- WC-79 row: drop the first `EVENT: nothing-left 43` from *Then*; adjust the trailing note (it fires once 43 is back at a human label and the hold passed); add WX-48 to *Diff*.
- New scenario WC-114 (epic) for the three tests above: the next free WC number; WC-114 when this plan was written, so check for a higher one first. *Diff*: WX-48.
