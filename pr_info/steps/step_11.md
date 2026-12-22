# Step 11 — Split `ResponseAssembler.add` (extract function, behaviour unchanged)

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_11.md` only.
> Extract the `done` handling of `ResponseAssembler.add` into `_add_done`. Remove its
> `noqa: C901`. Behaviour unchanged. One commit.

## WHERE

- `src/mcp_coder/llm/types.py`

## WHAT

```python
class ResponseAssembler:
    def add(self, event: StreamEvent) -> None: ...        # dispatch, unchanged otherwise
    def _add_done(self, event: StreamEvent) -> None:
        """Take usage, session id, result text and cost from a ``done`` event."""
```

## HOW

Move the body of today's `elif event_type == "done":` branch (usage, session_id,
result, cost_usd with its `bool` exclusion) into `_add_done`; the branch becomes
`self._add_done(event)`. The order of the `if`/`elif` chain and the comments stay.

## ALGORITHM

None beyond moving the code.

## DATA

Unchanged.

## TESTS

- `tests/llm/test_types.py` and `tests/llm/test_types_tool_event_times.py` stay
  unchanged and must pass. They already cover the `done` fields (usage, session id,
  result fallback, cost). If no test covers a `done` with a `bool` `cost_usd`, add one
  against the unchanged code first.
- Slow or integration tests: none.

## Done when

`ResponseAssembler.add` has no `noqa: C901`, and no `noqa: C901  # complexity baseline,
#1892` remains in the repository.
