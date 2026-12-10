# Step 2 — Engine: force marks from an action result to `PollContext.forced`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md` only
> (step 1 is done: `PollContext.forced` exists). TDD: write the tests first, then the
> code. Run format, mypy, ruff and the targeted unit tests
> (`tests/hub/core/test_engine_actions.py`, `tests/hub/core/test_engine_sources.py`,
> `tests/hub/core/test_engine_rate_limit.py`, unit filter from `.claude/CLAUDE.md`). One commit.

## WHERE

- `src/mcp_coder/hub/core/results.py`
- `src/mcp_coder/hub/core/scheduler.py`
- `src/mcp_coder/hub/core/engine_sources.py`
- `src/mcp_coder/hub/core/engine_actions.py`
- `src/mcp_coder/hub/core/engine.py`
- `tests/hub/core/test_engine_actions.py`
- `tests/hub/core/test_engine_sources.py`
- `tests/hub/core/test_engine_rate_limit.py`

## WHAT

### `results.py`

```python
@dataclass(frozen=True)
class ActionResult:
    ...
    payload: object | None = None
    force: Mapping[str, frozenset[IssueKey]] = field(default_factory=dict)
```

Docstring: `force` maps a source name to the keys its next run re-checks, bypassing
cached results.

### `scheduler.py`

```python
@dataclass
class ItemState:
    ...
    forced: frozenset[IssueKey] = frozenset()
```

Docstring: "Sources only: `forced` holds the keys the next run gets as
`PollContext.forced`." Import `IssueKey` from `.model`.

### `engine_sources.py` — `SourceRunner`

```python
def add_forced(self, marks: Mapping[str, frozenset[IssueKey]]) -> None:
    """Add force marks; the source's next run takes them. Unknown names are ignored."""

def start_source(self, name, *, full, waiters) -> None            # takes the marks
def _run_source(self, name: str, ctx: PollContext) -> None         # passes ctx.forced on
def _finish_source(self, name, result, error, forced: frozenset[IssueKey]) -> None
def _release_source(self, name: str, put_back: frozenset[IssueKey]) -> tuple[...]
```

### `engine_actions.py` — `ActionRunner`

New keyword-only constructor argument
`force: Callable[[Mapping[str, frozenset[IssueKey]]], None]`, stored as `self._force`.

### `engine.py`

```python
self._action_runner = ActionRunner(
    ...,
    refresh=self.refresh,
    force=self._source_runner.add_forced,
)
```

## HOW

- `ActionRunner._finish`: call `self._force(result.force)` inside the `try`, right
  after `self._publish()` (so before `future.set_result` in `finally` and before the
  `refresh` loop). A raising merge / publish skips it; the `refresh` loop still runs.
- `start_source`: the rate-limit early return and the "running → queue re-run" path
  do not touch `item.forced`. The marks are taken in the block that sets
  `item.running = True`.
- `_finish_source`: in the `finally`, pass
  `forced if outcome is not RefreshOutcome.DONE else frozenset()` to `_release_source`.
- `_release_source`: union `put_back` into `item.forced` in its existing lock block,
  before it reads `item.rerun` — so the queued re-run (started afterwards) takes them.
- Update the `_finish` / `_finish_source` docstrings to name the marks.

## ALGORITHM

```
add_forced(marks):
  with lock: for name, keys in marks: item = items.get(name); if item and keys: item.forced |= keys

start_source (locked block, not running):
  item.running = True; ...; forced, item.forced = item.forced, frozenset()
  ctx = PollContext(..., full=full, forced=forced)

_release_source(name, put_back):
  with lock: item.running = False; item.forced |= put_back; ...read rerun as today
```

## DATA

- `ItemState.forced`: `frozenset[IssueKey]`, default empty.
- `PollContext.forced`: the taken set (empty when nothing was marked).
- `_release_source` return value unchanged.

## Tests (write first)

Engine tests drive the real engine with `FakeSource` (it records every
`PollContext` in `contexts`; `gate` blocks a poll) and a test action returning
`ActionResult(ok=True, force={"src": frozenset({K1})}, refresh={"src": False})`.
Use the `_action` / `_start` helpers of each test file.

`tests/hub/core/test_engine_actions.py`:

1. Marks set after a successful merge and publish: run the action, wait for the next
   poll → `src.contexts[-1].forced == {K1}`.
2. No marks after a failing merge: `monkeypatch.setattr(engine._action_runner,
   "_merge", raising)`; run the action → the requested refresh still polls, with
   `forced == frozenset()`; a further `engine.refresh("src")` also gets an empty set.
3. Same with a raising `_publish` (patch `engine._action_runner._publish`).
4. A `force` entry for an unknown source name is ignored (no error, result ok).

`tests/hub/core/test_engine_sources.py` (call `engine._source_runner.add_forced(...)`
directly where no action is needed):

5. Taken by `start_source`: `add_forced({"src": {K1}})`, `engine.refresh("src")` →
   that poll has `forced == {K1}`; the next refresh has `forced == frozenset()`
   (not put back after `DONE`).
6. Put back when the poll raises: `src.result = RuntimeError("boom")`; refresh →
   `ERROR`, context has `{K1}`; restore the result; refresh again → `{K1}` again.
7. Put back when the poll succeeds but the merge fails: `add_forced({"src": {K1}})`;
   `monkeypatch.setattr(engine._state, "merge", raising)`; refresh → `ERROR`, context
   has `{K1}`; undo the patch; refresh again → that run gets `{K1}` again.
8. Put back (union) before a queued re-run: `src.gate.clear()`, `add_forced({K1})`,
   refresh (run 1 blocks with `{K1}`, failing result); `add_forced({K2})` and refresh
   during the run (queues a re-run); release the gate → run 2 gets `{K1, K2}`.
9. A refresh of the same key during a forced `DONE` run is applied on the re-run:
   as 8 with a succeeding result and `add_forced({K1})` during the run → run 2 gets `{K1}`.

`tests/hub/core/test_engine_rate_limit.py` (its fake clock, `_limit()` and `RESET`
helpers already live there):

10. Put back when the poll raises a `GitHubRateLimitError` on a `cost="github"` source:
    `add_forced({"gh": {K1}})`; refresh → `ERROR`, engine paused; a refresh during the
    pause → `PAUSED`, no new poll; advance the clock to `RESET`, `tick()` → the run
    gets `{K1}`. `tick()` starts the source only once both `reset_at` and
    `last_started + interval` have passed; both hold here (`RESET = NOW + 10 min`,
    `FakeSource` default interval 1 min).

If a test file exceeds the file-size limit (`check_file_size`), put the new tests into
`tests/hub/core/test_engine_forced.py` instead.

## Commit

`feat(hub): carry force marks from action results to source polls`
