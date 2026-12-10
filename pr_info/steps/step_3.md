# Step 3 — `build_refresh` re-reads the issue of a started build

## LLM prompt

> Read `pr_info/steps/summary.md` (design change 3), then implement
> `pr_info/steps/step_3.md` only. Step 2 (`STARTED_BUILDS`, `StartKey` in
> `sources/jenkins.py`) is done. Test first: create
> `tests/hub/core/sources/test_build_refresh_started.py`, run it (fails), then change
> `src/mcp_coder/hub/core/sources/build_refresh.py`. The existing
> `tests/hub/core/sources/test_build_refresh.py` must pass unchanged. Run mypy, ruff,
> the targeted pytest (unit filter from CLAUDE.md) for both build_refresh test files,
> then the full unit suite once. Format, then one commit:
> `feat(hub): re-read the issue when its workflow build starts (#1725)`.

Precondition: `STARTED_BUILDS` and `StartKey` exist in
`src/mcp_coder/hub/core/sources/jenkins.py`. If not, write one line to
`pr_info/.blocked.txt` and stop.

## WHERE

- `src/mcp_coder/hub/core/sources/build_refresh.py`
- `tests/hub/core/sources/test_build_refresh_started.py` (new)
- `docs/hub/data-model.md` §5.2: one paragraph after "**Launch bot cycle** (F4)"

## WHAT

New imports:

```python
from mcp_coder.config.workflow_mapping import BUSY_OF_STEP, DISPATCH_OF_STEP
from .jenkins import FINISHED_BUILDS, STARTED_BUILDS, StartKey
```

Do **not** import from `..cycles.launch_bot`: no module in `hub/core/sources` imports
`cycles`, and `launch_bot` pulls in `workflows.coordinator.*` just for one string.

New constants / helpers:

```python
LAUNCH_BOT_CYCLE = "launch_bot"
"""Name of the Launch bot cycle; must equal ``cycles.launch_bot.CYCLE_NAME``
(source of truth, checked by a test)."""

START_RETRIES = 3
"""Re-reads after the first read of a started build while its busy label is absent."""


def _labels(issue: IssueData | None) -> list[str]: ...


def _start_settled(step: str, data: IssueData | None, reads: int) -> bool:
    """Return whether a started build needs no further read.

    Settled when the issue is gone, holds the busy label, holds another status
    label than the step's dispatch label, or ``reads`` exceeds ``START_RETRIES``.
    """
```

`BuildRefreshSource` state (in `__init__`):

```python
self._failures: dict[BuildKey | StartKey, tuple[int, datetime]] = {}  # widened type
self._start_done: set[StartKey] = set()
"""Started builds needing no further read; trimmed to ``STARTED_BUILDS``."""
self._start_reads: dict[StartKey, tuple[int, datetime | None]] = {}
"""Reads done per started build and the ``STARTED_BUILDS`` time of the last read."""
```

`_due` and `_record_failure` take `BuildKey | StartKey` (body unchanged).

New private methods (keep `poll` short for pylint):

```python
def _finished_todo(self, ctx: PollContext, now: datetime) -> dict[IssueKey, list[BuildKey]]
    # existing finished-build selection + trimming of _done, moved out of poll
    # (the _failures trim stays in poll, see HOW)

def _started_todo(
    self, ctx: PollContext, now: datetime
) -> tuple[dict[IssueKey, list[StartKey]], datetime | None]
    # returns per key the due pairs, and STARTED_BUILDS.fetched_at
```

`poll` signature and return type unchanged; docstring and module docstring say
"started and finished builds".

## HOW

- `_failures` trimming runs **once, in `poll`**, before the two helpers: keep entries
  whose key is in the union of the listed finished builds and the listed started
  pairs (`STARTED_BUILDS` value, also while the Launch bot cycle runs). Neither
  `_finished_todo` nor `_started_todo` touches `_failures` — moving the existing trim
  line into `_finished_todo` would wipe the started-pair back-off on every poll.
- One read per key: iterate over `finished_todo.keys() | started_todo.keys()`; the
  existing try/except is reused; on a non-rate-limit error record a failure for every
  build key **and** pair of that key (warning only if any of them had no failure yet).
- Started-read bookkeeping is collected in locals and applied after the loop (like
  `marked`), so a `GitHubRateLimitError` leaves `_start_reads` unchanged.
- Memory `refreshed_at` and `issues` / `removed_issues` exactly as for finished reads.

## ALGORITHM

`_started_todo`:
```
fact = snapshot.global_facts.get(STARTED_BUILDS); listed = fact.value or frozenset(); at = fact.fetched_at
trim _start_done / _start_reads to listed
cycle = snapshot.cycles.get(LAUNCH_BOT_CYCLE); if cycle and cycle.running: return {}, at
for (key, step) in listed not in _start_done, key in active_keys, step in BUSY_OF_STEP:
    if BUSY_OF_STEP[step] in labels of snapshot.issues.get(key): _start_done.add(pair); continue
    reads, last = _start_reads.get(pair, (0, None))
    waiting_for_poll = last is not None and (at is None or at <= last)
    if waiting_for_poll or not _due(pair, now): continue
    todo[key].append(pair)
```

After a successful read of `key` (`data`), per due pair:
```
reads = _start_reads.get(pair, (0, None))[0] + 1
if _start_settled(step, data, reads): new_done.add(pair)
else: new_reads[pair] = (reads, at); clear pair's failure
```
`_start_settled`: `data is None` or busy in labels → True; statuses = labels starting
with `"status-"`; any status != `DISPATCH_OF_STEP[step]` → True; `reads > START_RETRIES`
→ True; else False.

## DATA

- `poll` returns `SourceResult(issues, removed_issues, memory)` as today; a started
  read adds the same entries as a finished read.
- `StartKey = tuple[IssueKey, str]` from `sources/jenkins.py`.

## Tests (`test_build_refresh_started.py`)

Fixtures: `K5 = ("owner/repo", 5)`, step `"implement"`
(dispatch `status-05:plan-ready`, busy `status-06:implementing`). `_ctx(pairs, at,
labels=..., active=..., launch_running=False, finished=())` builds a `PollContext`
with `STARTED_BUILDS: Fact(frozenset(pairs), at)`, snapshot issue `make_issue(5,
labels=...)`, optional `cycles={"launch_bot": CycleState(running=True)}` and optional
`FINISHED_BUILDS`. `FakeRefresh` returns scripted `IssueData` per number (copy from
`test_build_refresh.py`).

1. Stale label (dispatch label) in snapshot, read returns busy → one read, issue
   returned with `fetched_at == now`, `refreshed_at` set; next polls (newer `at`) →
   no read.
2. Busy label already in snapshot → no read, ever.
3. Read keeps returning the dispatch label → one read per newer `at`, 4 reads total
   (3 retries), then none.
4. No newer `at` (same fact time) → no retry.
5. Read returns no `status-*` label → retried on the next `at`.
6. Read returns another status label (e.g. `status-01b:blocked`) → no retry.
7. Launch bot cycle running → no read; after the cycle with busy label in snapshot →
   no read.
8. Step without `BUSY_OF_STEP` entry, inactive key → no read.
9. Rate limit propagates; after the pause (clock + 1 h, same fact) the pair is read
   again.
10. Non-rate-limit error → warning, not retried within `RETRY_BASE` even on newer
    `at`; retried after it; stale retries still capped at 3 after success.
11. Pair leaves the fact, then reappears → read again (new episode).
12. Finished build and started pair of the same key in one run → one read.
13. Missing `STARTED_BUILDS` fact → no read, no error.
14. `build_refresh.LAUNCH_BOT_CYCLE == cycles.launch_bot.CYCLE_NAME` (the test may
    import both modules).

## Docs

`docs/hub/data-model.md` §5.2, after the Launch bot paragraph:

```
**Started builds** (#1725): the `build_refresh` source re-reads (`refresh_issue_in_cache`) an issue once a new queued or running build of a step appears in `STARTED_BUILDS` and the cached labels lack the step's busy label; up to 3 retries on the next `jenkins` polls while the issue holds the dispatch label or no status label. Skipped while the Launch bot cycle runs — its own dispatch is already patched in.
```
