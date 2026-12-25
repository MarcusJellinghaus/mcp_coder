# Step 7 — Jenkins response time in the footer; CPU labelled as the local machine's

Issue #1937, section 5. See `pr_info/steps/summary.md` (design decisions: no engine change;
the history is a live object the source owns, so failed polls during an outage are
recorded and shown; median / max over successful polls).

## LLM prompt

> Read `pr_info/steps/summary.md` and this file, `pr_info/steps/step_7.md`. Implement step 7
> only: the `jenkins` source times `get_executor_summary` and keeps the last 30 polls
> (failed ones too); the footer shows the latest response time and a tooltip with median,
> maximum, failed polls and the last success; the CPU value gets a tooltip naming the local
> machine and leaves the Jenkins tooltip. Write the tests first, then the implementation.
> Do not change the engine. Finish with one commit containing tests, implementation and
> the doc updates, with all checks passing.

## WHERE

- `src/mcp_coder/hub/core/sources/jenkins.py` — `PollHistory`, `JenkinsExecutors.polls`, timing
- `src/mcp_coder/hub/core/footer/jenkins.py` — `render_executors`, `render_cpu`
- Docs: `docs/hub/requirements.md` (R-32: response time; CPU is the hub machine's load),
  `docs/hub/data-model.md` (footer row: `JenkinsExecutors.polls`, the source's live history),
  `docs/hub/data-inventory/snapshot-footer.md` (executors segment text and tooltip; CPU
  tooltip), `docs/hub/architecture.md` (Jenkins source row: times the executor summary)
- Docs, `docs/hub/architecture.md` (next to "The engine produces an immutable snapshot")
  and `docs/hub/data-model.md` (`JenkinsExecutors.polls`): state that the `PollHistory`
  inside the published `JenkinsExecutors` fact is a deliberate, mutable exception to the
  immutable-snapshot rule. Reason: a failed poll raises and cannot publish a new value,
  so the footer has to read the source's live history during an outage to count the
  failed polls. Readers read `polls.values` (an immutable tuple) once per render.
- Tests: `tests/hub/core/sources/test_jenkins.py`, `tests/hub/core/footer/test_jenkins.py`

## WHAT

```python
# sources/jenkins.py
POLL_HISTORY = 30
"""Polls kept for the footer's response-time statistics."""

class PollHistory:
    """Response times of the last ``POLL_HISTORY`` polls, oldest first, in ms;
    ``None`` = a failed poll. Owned and written by the ``jenkins`` source only.

    Live object: the published ``JenkinsExecutors`` holds a reference to it, and
    the engine keeps that value when a poll raises, so polls that fail during an
    outage are visible to the footer. ``values`` is an immutable tuple replaced
    as a whole on each change (one reference swap), so a reader on another
    thread always sees a consistent history.
    """
    values: tuple[float | None, ...]
    def append(self, ms: float | None) -> None: ...   # keeps the newest POLL_HISTORY
    def clear(self) -> None: ...

@dataclass(frozen=True)
class JenkinsExecutors:
    summary: ExecutorSummary
    waiting: BuildInfo | None
    capacity: int | None = None
    polls: PollHistory | None = None
    """The source's live poll history; read ``polls.values`` once per render."""

class JenkinsSource:
    def __init__(..., timer: Callable[[], float] = time.monotonic, ...) -> None: ...
    # self._polls = PollHistory()

    def poll(self, ctx: PollContext) -> SourceResult: ...          # wraps _poll_client
    def _poll_client(self, client: JenkinsClient, ctx: PollContext, now: datetime) -> SourceResult: ...

# footer/jenkins.py
CPU_TOOLTIP = "CPU load of this machine (the one the hub runs on)"
def _timing_lines(poll_ms: Sequence[float | None], last_ok: datetime | None) -> list[str]: ...
```

## HOW

- `poll()`: the not-configured branch stays as is. Otherwise
  `try: return self._poll_client(client, ctx, now)` /
  `except Exception: self._polls.append(None); raise` — any error of the poll is a failed
  poll, matching when the engine marks the source as failed (`Jenkins unreachable`).
- `_poll_client` holds today's body; it times only `get_executor_summary`
  (`started = self._timer()` before, ms after) and appends the time to `self._polls`
  right before the global facts are built; `JenkinsExecutors(..., polls=self._polls)`.
- `_client()`: when the client is (re)built after a `config.toml` change,
  `self._polls.clear()` (it may be another server).
- Footer, reachable: `poll_ms = fact.value.polls.values` (read once); text gets
  `" · {latest:.0f} ms"` when `poll_ms` ends in a number; tooltip lines (server, queue,
  capacity, waiting build) stay, the CPU line is removed, the timing lines are appended.
- Footer, unreachable (`state.last_error`): text unchanged; tooltip = the error, then the
  timing lines of the live history behind the last published `EXECUTORS` value (the
  engine keeps the value and only sets `Fact.error`; the history object already holds
  the failed polls of the outage). No poll has succeeded since start: no value, so the
  error alone.
- Last success = `snapshot.sources["jenkins"].last_ok` (existing).
- `render_cpu`: `FooterItem(text, CPU_TOOLTIP)`.

## ALGORITHM

```
_timing_lines(poll_ms, last_ok):
    ok = [ms for ms in poll_ms if ms is not None]; failed = len(poll_ms) - len(ok)
    lines = []
    if ok: lines.append(f"Response time: median {median(ok):.0f} ms, max {max(ok):.0f} ms"
                        f" over the last {len(poll_ms)} polls")
    if poll_ms: lines.append(f"Failed polls: {failed} of {len(poll_ms)}")
    if last_ok: lines.append(f"Last success: {hhmm(last_ok)}")
    return lines
```

## DATA

- `JenkinsExecutors.polls: PollHistory | None`; `polls.values` has at most 30 entries.
- Footer text e.g. `Jenkins: 2/4 busy · queue 1 · 45 ms`.

## TESTS

- `tests/hub/core/sources/test_jenkins.py`:
  - a fake timer gives 0.000 then 0.045 s: `EXECUTORS.value.polls.values == (45.0,)`
  - after one success, a failing `get_executor_summary` raises out of `poll`, and the
    history object of the published value already reads `(45.0, None)` (no new
    publish needed); the same for a failing `get_builds_overview` after a successful
    summary (the poll counts as failed, no time is kept)
  - after 31 polls only the newest 30 are kept
  - a changed config mtime (client rebuilt) clears the history
- `tests/hub/core/footer/test_jenkins.py`: update the exact texts:
  - reachable text ends in `· 45 ms`; tooltip has no `CPU` line and ends with the
    response-time, failed-polls and last-success lines
  - two successful polls and one failed: median / max over the two, `Failed polls: 1 of 3`
  - unreachable with a last published value: tooltip = error, then the timing lines;
    without a value: the error alone (existing tests)
  - outage: one success, then N = 3 failed polls appended to the same history while
    `state.last_error` is set → tooltip = error, then `Failed polls: 3 of 4`
    (`Failed polls: N of M`, M = all polls kept) and median / max of the one success
  - `render_cpu` → `FooterItem("CPU 38 %", CPU_TOOLTIP)`
- Slow / integration tests: none.
