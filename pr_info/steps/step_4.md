# Step 4 — "Unchanged since" per key → `RowMemory.pr_unchanged_since`

Data part of the "assessment age" tooltip line (change 5). See
`pr_info/steps/summary.md`, section "3. Assessment age without breaking row
equality".

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_4.md`).
> Implement only this step, test first: the `pr_health` source keeps a
> `since` time per issue entry and per PR-row entry that stays the same while
> the `PrHealth` value is equal, and sends it as
> `RowMemory.pr_unchanged_since` through `SourceResult.memory`. Do not put the
> time into `PrHealth` or `Fact`. Run the project's checks for the changed
> modules and commit once.

## WHERE

- `src/mcp_coder/hub/core/memory.py`
- `src/mcp_coder/hub/core/sources/pr_health.py`
- Tests: `tests/hub/core/sources/test_pr_health.py`,
  `tests/hub/core/sources/test_pr_health_open_prs.py`

## WHAT

`memory.py` — new field on `RowMemory`:

```python
pr_unchanged_since: datetime | None = None
"""Since when ``pr_health`` has reported the same ``PrHealth`` for this key (issue or PR row)."""
```

`sources/pr_health.py`:

```python
@dataclass(frozen=True)
class _Entry:            # + since: datetime | None = None
@dataclass(frozen=True)
class _PrEntry:          # + since: datetime | None = None

def _since(old: PrHealth | None, old_since: datetime | None,
           new: PrHealth | None, now: datetime) -> datetime | None:
    """Return ``old_since`` while the health is unchanged, else ``now``; ``None`` without a health."""

def _memory_update(pr_number: int | None, since: datetime | None) -> MemoryUpdate:
    """Return the update setting ``pr_unchanged_since`` and, with a number, ``last_pr_number``."""
```

`_memory_update` replaces `_pr_number_update` (remove the old function).

## HOW

- `_remember`: `since = _since(prev.fact.value if prev else None, prev.since if prev else None, health, now)`; store it in the new `_Entry`.
- `_failed`: keep `prev.since` (the value is the previous one, unchanged).
- `_pr_row`: `since = _since(entry.row.health if entry else None, entry.since if entry else None, health, run.now)`; store it in the new `_PrEntry`.
- `poll`, memory dict:
  - issue facts: same condition as today (value has a `pr_number`) →
    `_memory_update(value.pr_number, self._memory[key].since)`;
  - PR rows: for each collected row with `row.health is not None` →
    `_memory_update(None, self._pr_memory[row.key].since)`.
- Update the `poll` docstring "Returns" (memory update now also carries
  `pr_unchanged_since`, and PR rows get one).

## ALGORITHM

```
def _since(old, old_since, new, now):
    if new is None: return None
    if old_since is not None and old == new: return old_since
    return now
```

## DATA

`SourceResult.memory[key](RowMemory())` →
`RowMemory(last_pr_number=<n>, pr_unchanged_since=<since>)` for issue keys with
an open PR; `RowMemory(pr_unchanged_since=<since>)` for PR-row keys. Keys
without a PR get no update (unchanged behaviour; existing "no memory update"
tests stay valid).

## Tests (write first)

With `FakeClock` advancing between polls (force re-assessment via `forced`
or a non-final health where needed):

- issue with a PR, same health on two runs → `pr_unchanged_since` equals the
  first run's time on both;
- health changes on the second run → `pr_unchanged_since` is the second
  run's time;
- a failed run after a good one keeps the previous `since`;
- PR row (open-PR test file): same health twice → stable time under the PR
  key; changed health → new time;
- existing `last_pr_number` tests still pass (the update also sets it).
