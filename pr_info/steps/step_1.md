# Step 1 — "All busy" from capacity: rule, wait reason, callers

## LLM prompt

Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md`
(issue #1807). Tests first, then the code. Keep the change minimal: no new
types, `ExecutorSummary` and `jenkins_tools/watch_stuck.py` unchanged. One commit.

## WHERE

- `src/mcp_coder/jenkins_operations/label_mismatch.py`
- `src/mcp_coder/hub/core/assess/jenkins_mismatch.py`
- `src/mcp_coder/hub/core/cycles/launch_bot.py`
- `tests/jenkins_operations/test_label_mismatch.py`
- `tests/hub/core/assess/test_jenkins_mismatch.py`
- `tests/hub/core/cycles/test_launch_bot_warning.py`
- `docs/configuration/config.md`
- `docs/hub/data-inventory/snapshot-footer.md` (bot-summary bullet only)

## Tests first

`tests/jenkins_operations/test_label_mismatch.py`:
- `test_executors_idle`: parametrize with a third value `capacity` (existing
  rows get `None`, behaviour unchanged) and call
  `executors_idle(executors, capacity=capacity)`. New rows:
  - `ExecutorSummary(busy=5, total=7, queued=0)`, capacity 5 → not idle (`at-capacity`)
  - `ExecutorSummary(busy=6, total=7, queued=0)`, capacity 5 → not idle (`above-capacity`)
  - `ExecutorSummary(busy=2, total=2, queued=0)`, capacity 5 → idle (`capacity-replaces-total`)
- `FIRING`: new row
  `{**PICKUP, "executors": ExecutorSummary(busy=5, total=7, queued=0), "capacity": 5}`
  → `"waiting"`, `"waiting: executors busy 5/5"`, id `waiting-executors-busy-at-capacity`.
  Existing rows (capacity unset) keep today's `{busy}/{total}` text.

`tests/hub/core/assess/test_jenkins_mismatch.py`:
- New test: global facts
  `{EXECUTORS: Fact(JenkinsExecutors(ExecutorSummary(busy=5, total=7, queued=0), None, capacity=5), NOW)}`,
  row `_facts(PLAN_READY)`, `memory=_seen(PLAN_READY, 10)`, `settings=LAUNCH_BOT_ON`
  → `draft.why == ["waiting: executors busy 5/5"]`.

`tests/hub/core/cycles/test_launch_bot_warning.py`:
- `_ctx` gains keyword `capacity: int | None = None`, used as
  `JenkinsExecutors(executors, None, capacity)`.
- `test_busy_queued_or_unknown_executors_raise_no_waiting_warning`: parametrize
  over `(executors, capacity)`; existing rows get `None`; new row
  `(ExecutorSummary(busy=5, total=7, queued=0), 5)`, id `all-busy-at-capacity`.
  Pass `capacity=capacity` to both `_ctx` calls.

## WHAT / HOW

`label_mismatch.py`:
- `MismatchFacts`: add last field `capacity: int | None = None`; docstring
  attribute line: "Configured executor capacity; None when unset. Replaces
  ``executors.total`` as the all-busy limit."
- `def _all_busy(executors: ExecutorSummary, *, capacity: int | None = None) -> bool`
- `def executors_idle(executors: ExecutorSummary, *, capacity: int | None = None) -> bool`
  — passes `capacity` to `_all_busy`; docstring documents the argument.
- `def _wait_reason(executors: ExecutorSummary | None, *, capacity: int | None = None) -> str`
  — passes `capacity` to `executors_idle` / `_all_busy`.
- `check_label_mismatch`: `_wait_reason(facts.executors, capacity=facts.capacity)`.

`jenkins_mismatch.py` (`mismatch_facts`): add `capacity=executors.value.capacity`
to the `MismatchFacts(...)` call.

`launch_bot.py` (`_waiting_warning`):
`executors_idle(executors.value.summary, capacity=executors.value.capacity)`.

## ALGORITHM

```
_limit = capacity if capacity is not None else executors.total
_all_busy  -> executors.busy >= _limit > 0
executors_idle -> not _all_busy(...) and executors.queued == 0
_wait_reason (when not idle):
    all busy -> "executors busy {busy}/{_limit}"
    queued   -> "queue: {queued}"
```

Compute the limit once in a small private helper
`_limit(executors, capacity) -> int` used by `_all_busy` and `_wait_reason`, so
the rule and the text cannot drift apart.

## DATA

- `MismatchFacts.capacity: int | None` (default `None`).
- `_all_busy` / `executors_idle` → `bool`; `_wait_reason` → `str`, e.g.
  `"waiting: executors busy 5/5"`, `"waiting: executors busy 2/2; queue: 3"`
  (capacity unset).

## Docs

- `docs/configuration/config.md`, `executor_capacity` row and the paragraph
  below the table: the value is shown by the hub and `/epic_run`, and also
  decides when the hub treats the executors as all busy (the row's wait reason
  and the launch bot's waiting warning): all busy = busy ≥ capacity. Set it to
  get those right; unset, all busy is busy ≥ the server's online total
  (built-in node included), which in practice is not reached. It still does not
  change the coordinator's capacity gate. With agents offline, capacity can
  exceed the online executors and all busy may not be reached.
- `docs/hub/data-inventory/snapshot-footer.md`, the "Bot summary" bullet: "idle
  executors" → "executors not all busy (busy < `coordinator.executor_capacity`
  when set, else < the server total)".
