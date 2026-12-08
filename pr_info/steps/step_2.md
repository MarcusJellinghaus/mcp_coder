# Step 2 — `TasksContributor`, `TASKS` cell and memo

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md`:
> write `tests/hub/core/assess/test_tasks.py` first, then the contributor, its
> registration and the `test_contributor_spec` update. Run pylint, pytest (fast
> unit tests, `-n auto`), mypy and lint-imports; format; one commit.

## Precondition

`src/mcp_coder/hub/core/tasks.py` exports `count_tasks` and `TaskCount`
(step 1). If not, write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- Create `src/mcp_coder/hub/core/assess/tasks.py`
- Modify `src/mcp_coder/hub/core/assess/__init__.py`
- Create `tests/hub/core/assess/test_tasks.py`
- Modify `tests/hub/core/assess/test_next_action.py`

## WHAT

```python
TASKS: CellKey[TaskCount] = CellKey("tasks")

class TasksContributor:
    """Sets ``TASKS`` from the cached body; memoised per issue (see module docstring)."""
    name = "tasks"
    order = 130

    def __init__(self) -> None:
        self._last_ctx: AssessContext | None = None
        self._previous: dict[IssueKey, tuple[str, TaskCount | None]] = {}
        self._current: dict[IssueKey, tuple[str, TaskCount | None]] = {}

    def contribute(self, facts: RowFacts, ctx: AssessContext, draft: RowDraft) -> None:
        """Set the Tasks cell when the body has at least one task."""
```

## HOW

- Imports: `from ..model import AssessContext, CellKey, IssueKey, RowFacts`,
  `from ..tasks import TaskCount, count_tasks`, `from .base import RowDraft`.
  Call `count_tasks` through the module-level name so tests can monkeypatch
  `mcp_coder.hub.core.assess.tasks.count_tasks`.
- Module docstring states: reads the cached `body` (no GitHub call); runs on
  context rows too; the memo is a stated exception to contributor purity
  (re-parsing every body on every publish is avoidable work); a new publish is
  detected by `AssessContext` identity (`ctx.now` repeats under `FakeClock`);
  the body itself is the memo key check (`updated_at` is unreliable); no lock,
  all publishes run on the single `hub-publish` worker.
- `assess/__init__.py`: import `TasksContributor` (alphabetical) and insert
  `TasksContributor()` right after `AttentionContributor()` in `CONTRIBUTORS`
  so the list stays in ascending `order`.

## ALGORITHM

```
if ctx is not self._last_ctx:
    self._last_ctx = ctx; self._previous, self._current = self._current, {}
body = facts.issue.value["body"] if facts.issue.value is not None else ""
hit = self._previous.get(facts.key)
count = hit[1] if hit is not None and hit[0] == body else count_tasks(body)
self._current[facts.key] = (body, count)
if count is not None: draft.set_cell(TASKS, count)
```

## DATA

`draft.cells["tasks"]` = `TaskCount`; no entry for a body without tasks.

## Tests (`tests/hub/core/assess/test_tasks.py`, write first)

Issues are built as `{**make_issue(n), "body": ...}`; facts via
`make_row_facts`, contexts via `make_context()` (one call = one publish),
`RowDraft()` per row. No edit to `tests/hub/conftest.py`.

Every memo test creates its own `TasksContributor()`; never use the registered
`CONTRIBUTORS[...]` instance: its memo persists across tests in an xdist
worker, so call counts would depend on test order.

- `test_contributor_spec`: `("tasks", 130)`.
- body with tasks → `draft.cells["tasks"]` equals `count_tasks(body)`;
  body without tasks → no `"tasks"` key.
- counting helper: monkeypatch `count_tasks` in the contributor module with a
  wrapper that counts calls and delegates to the real function.
- unchanged body, new publish → 0 extra calls, same cell.
- changed body, new publish → 1 call, new count (cache refreshed the body).
- memo keeps only the latest publish's keys: publish {A, B}, then {A}, then {B}
  → B is parsed again (1 call).
- scale check: a fresh `TasksContributor()`, 10,000 issues with small task
  bodies; first publish → 10,000 calls; second publish (new context, same
  bodies) → 0 calls. No timing assertion.

`tests/hub/core/assess/test_next_action.py::test_contributor_spec`: add
`("tasks", 130)` after `("attention", 120)`, import `TasksContributor`, add
`assert isinstance(CONTRIBUTORS[3], TasksContributor)` and shift the later
indexes by one.
