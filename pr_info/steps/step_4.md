# Step 4 — Executor / queue summary

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_4.md`.
> Step 3 added `JenkinsClient._get_json` and `builds.parameter_value`; reuse
> them. Write the tests first, then the code. Run all checks, then make
> exactly one commit.

## WHERE

- `src/mcp_coder/jenkins_operations/models.py`: replace `QueueSummary` with `ExecutorSummary`
- `src/mcp_coder/jenkins_operations/__init__.py`: export and docstring
- `src/mcp_coder/jenkins_operations/builds.py`: pure parsers
- `src/mcp_coder/jenkins_operations/client.py`: `get_executor_summary`
- `tests/jenkins_operations/test_models.py`: replace `TestQueueSummary`
- `tests/jenkins_operations/test_builds.py`: parser tests
- `tests/jenkins_operations/test_client_executors.py` (new)

## WHAT

`models.py`:

```python
@dataclass(frozen=True)
class ExecutorSummary:
    """Executors and queue of the whole Jenkins server.

    Attributes:
        busy: Busy executors
        total: All executors
        queued: Queue items with build parameters (a parameterless
            PlaceholderTask of a build waiting for an agent is not counted)
        queued_labels: The LABEL parameter of each counted item that has one
    """
    busy: int
    total: int
    queued: int
    queued_labels: tuple[str, ...] = ()
```

- No custom `__str__`. Delete `QueueSummary`.
- Update the module docstring example to
  `>>> ExecutorSummary(busy=2, total=4, queued=1, queued_labels=("r - #5 - implement",))`
  with its dataclass repr as output.

`builds.py`:

```python
def parse_executors(computer: dict[str, Any]) -> tuple[int, int]: ...
    # (busyExecutors, totalExecutors); missing → 0

def parse_queue(queue: dict[str, Any]) -> tuple[int, tuple[str, ...]]: ...
    # (number of items with parameters, their LABEL values)

EXECUTORS_QUERY = "?tree=busyExecutors,totalExecutors"
QUEUE_QUERY = "?tree=items[id,inQueueSince,actions[parameters[name,value]]]"
```

`client.py` (imports `EXECUTORS_QUERY`, `QUEUE_QUERY`, `parse_executors`,
`parse_queue` from `.builds`):

```python
# No @log_function_call: the hub polls it every 10 s; the caller logs.
def get_executor_summary(self) -> ExecutorSummary: ...
```

## Line budget (`client.py`, limit 750)

- Before step 3: 661 lines.
- Step 3 adds about 45: imports and `_T` (~3), `_get_json` (~18, docstring
  one summary line plus `Raises:`), `get_builds_overview` (~24, short
  `Args`/`Returns`/`Raises` docstring, body ~8 lines). Target ≤ 706.
- Step 4 adds about 20: import line (~2), `get_executor_summary` (~18,
  short docstring, body = two `_get_json` calls and the `ExecutorSummary`).
  Target ≤ 726 after step 4.
- All query strings and JSON parsing stay in `builds.py`. If
  `check_file_size` still reports `client.py` over 750, shorten the new
  docstrings further; do not add an allowlist entry.

## HOW

- `get_executor_summary` makes two `_get_json` calls: `("computer",
  EXECUTORS_QUERY, "Failed to read Jenkins executors", parse_executors)` and
  `("queue", QUEUE_QUERY, "Failed to read the Jenkins queue", parse_queue)`.
  python-jenkins `get_info` turns these into `computer/api/json?tree=…` and
  `queue/api/json?tree=…`.
- `__init__.py`: `from .models import BuildInfo, ExecutorSummary, JobStatus`.
  In `__all__` and the "Main Components" docstring, `QueueSummary` →
  `ExecutorSummary`.
- Search the repo for `QueueSummary` (`mcp__mcp-workspace__search_files`,
  `src/**` and `tests/**`). After this step none is left. Design docs under
  `docs/hub/` may keep it.

## ALGORITHM

```
parse_executors: return int(computer.get("busyExecutors") or 0), int(computer.get("totalExecutors") or 0)

parse_queue: queued, labels = 0, []
    for item in queue.get("items") or []:
        if not any(isinstance(a, dict) and a.get("parameters") for a in item.get("actions") or []): continue
        queued += 1
        label = parameter_value(item.get("actions"), "LABEL"); if label: labels.append(label)
    return queued, tuple(labels)
```

## DATA

`ExecutorSummary(busy, total, queued, queued_labels)`.

## Tests (write first)

`test_models.py`, replacing `TestQueueSummary`: construction, default
`queued_labels == ()`, frozen (assignment raises
`dataclasses.FrozenInstanceError`).

`test_builds.py`:

- `parse_executors({"busyExecutors": 2, "totalExecutors": 4}) == (2, 4)`;
  `parse_executors({}) == (0, 0)`.
- `parse_queue`, using three items: one with a `LABEL` parameter, one
  `PlaceholderTask` without parameters (`actions: [{}]`), and one with
  parameters but no `LABEL`. Result: `(2, ("r - #5 - implement",))`.
  `parse_queue({}) == (0, ())`.

`test_client_executors.py`:

- Two `get_info` calls:
  `call(item="computer", query=EXECUTORS_QUERY)` and
  `call(item="queue", query=QUEUE_QUERY)`. The result is a full `ExecutorSummary`.
- `get_info` raising `JenkinsException` → `JenkinsError`, and no ERROR log
  record at all: with `caplog.set_level(logging.DEBUG)`,
  `not any(r.levelno >= logging.ERROR for r in caplog.records)` (no logger
  filter, as in step 3).

## Commit

`feat(jenkins): add executor and queue summary`
