# Step 2 — `pr_health` remembers the last PR number

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md` only (step 1 is done: `RowMemory.last_pr_number` exists).
> Follow TDD: write the tests first, then the code. Run the code quality checks from `.claude/CLAUDE.md` (mypy, ruff, the targeted pytest run with the unit marker filter), format, and make exactly one commit.

## WHERE

- `src/mcp_coder/hub/core/sources/pr_health.py`
- `tests/hub/core/sources/test_pr_health.py`

## WHAT

```python
def _pr_number_update(number: int) -> MemoryUpdate:
    """Return the memory update setting ``last_pr_number`` to ``number``."""
```

`PrHealthSource.poll` returns `SourceResult(facts=facts, memory=memory)`.

## HOW

- Import `dataclasses`, `RowMemory` from `..memory` and `MemoryUpdate` from `..results`. The Jenkins source's `_last_build_update` is the model to follow.
- Build the updates in `poll` after `facts` is complete, not in `_remember`. `_remember` returns a `Fact` inside `_assess_repo`.
- Update the `poll` docstring's `Returns:` to mention the memory updates.

## ALGORITHM

```
memory = {
    key: _pr_number_update(fact.value.pr_number)
    for key, fact in facts.items()
    if fact.value is not None and fact.value.pr_number is not None
}
return SourceResult(facts=facts, memory=memory)
```

A `None` value, a `pr_number=None` result or an errored result with no previous value produces no update. The remembered number is therefore never cleared. `_failed` keeps the previous value, so re-sending its number is harmless.

## DATA

`SourceResult.memory: dict[IssueKey, MemoryUpdate]`. Each update returns `dataclasses.replace(memory, last_pr_number=number)`.

## Tests (write first)

- A fact with `pr_number=42`: `result.memory[key](RowMemory()).last_pr_number == 42`, and the other fields are kept.
- A result with `pr_number=None` (PR just merged, issue still open): `key not in result.memory`.
- An errored result (`_failed`, "repo not configured", or the caches being unavailable) with no previous value: no update.
- Merging into `EngineState` (optional, through `EngineState.merge`): after a `42` result followed by a `None` result, memory still holds `42`.
