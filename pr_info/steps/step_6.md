# Step 6 — Epic quiet-period line

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_6.md` with TDD: tests first, then code. Contract rows: WX-40, WC-74, WC-84 and the quiet-line format row. One commit. Then run the full unit suite once.

## WHERE

- `src/mcp_coder/hub/core/watch/options.py` — `QUIET_LINE_AFTER`
- `src/mcp_coder/hub/core/watch/epic_watch.py` — `EpicWatch.__init__` (`_said_at`), new `EpicWatch.step` override
- Tests: `tests/hub/core/watch/test_scenarios_epic.py`

## WHAT

```python
# options.py
QUIET_LINE_AFTER = timedelta(minutes=25)
"""Epic mode: a ``still watching`` line after this long without a printed line.

Below the Monitor's 30 min and the follower's 35-min idle limit
(``IDLE_LIMIT_SECONDS`` in ``utils/watch_follow.py``).
"""

# epic_watch.py
QUIET_LINE = "still watching"

class EpicWatch(Watch):
    def step(self, snapshot: HubSnapshot | None, now: datetime) -> StepOutput:
        """Add ``still watching`` after ``QUIET_LINE_AFTER`` without a printed line."""
```

`__init__`: `self._said_at: datetime | None = None`.

## ALGORITHM

```
output = super().step(snapshot, now)
if output.lines or not self._state.started:
    self._said_at = now; return output
if output.exit_code is None and self._said_at is not None and now - self._said_at >= QUIET_LINE_AFTER:
    self._said_at = now
    return dataclasses.replace(output, lines=(stamped(now, QUIET_LINE),))
return output
```

`stamped` comes from `.lines`. No `EVENT:` prefix: `/epic_run` treats it as "one short line, no tool calls"; the follower's `EVENT` regex matches it already (`utils/watch_follow.py` unchanged).

## Tests (write first)

- `test_wc84_no_idle_result_in_epic_mode`: after `PR_CREATED_START`, the remaining lines are all `ts("still watching")`, exactly 6 of them: the test keeps its `run_for(harness, timedelta(hours=3), 10 * MINUTE)`, so a quiet line falls on every third 10-min step (30 min after the last line) — check the count against the harness's actual step times and adjust if the start offset shifts it. No "≤ 25 min apart" check with a 10-min step. Assert `watch_follow.EVENT.match` on a raw quiet line and that it contains no `EVENT:`.
- `test_wc74_heartbeat_once_per_interval`: expected list gains `ts("still watching")` lines in the silent spells between `watching` and the heartbeats; `test_wc74_build_older_than_report…` unchanged (no 25-min silence).
- Any other epic test that runs longer than 25 min without a line (e.g. the WC-73 stall test, WC-98 from step 5) gains its quiet lines; run the epic tests to find them.

## DATA

`StepOutput` unchanged; at most one extra stdout line per quiet spell.
