# Step 1 — `ResponseAssembler` passes `cost_usd` through

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md`.
> TDD: add the tests first, then change the code. Run pylint, pytest (fast unit
> markers from the summary), mypy, ruff check and format_code; everything must
> pass. Make exactly one commit for this step.

## WHERE

- `src/mcp_coder/llm/types.py` — `ResponseAssembler`, `StreamEvent` docstring
- `src/mcp_coder/llm/providers/claude/claude_code_cli.py` — "Returns" docstring of `ask_claude_code_cli` only
- `tests/llm/test_types.py` — new tests next to `test_response_assembler_done_event`

## WHAT

No new public functions.

- `ResponseAssembler.__init__` gets a new attribute `self._cost_usd: float | None = None`.
- `ResponseAssembler.add` sets it from a `done` event.
- `ResponseAssembler.result` adds `raw_response["cost_usd"]` when it is set.

## HOW

- `done` branch of `add()`:
  ```python
  cost = event.get("cost_usd")
  if isinstance(cost, (int, float)) and not isinstance(cost, bool):
      self._cost_usd = float(cost)
  ```
  This is the same guard `ask_claude_code_cli` already uses.
- `result()`: `if self._cost_usd is not None: raw_response["cost_usd"] = self._cost_usd`. Place it next to the `usage` line.
- `StreamEvent` docstring: change the `done` line to
  `{"type": "done", "usage": {...}, "result": "...", "cost_usd": float | None}` and add "`cost_usd` is copied into `raw_response["cost_usd"]` when numeric".
- `ask_claude_code_cli` "Returns" list: add `- cost_usd: Total cost in USD (when the result message reports one)`.

## DATA

`raw_response` gains an optional key `"cost_usd": float`. It is absent when the `done` event has no numeric cost (e.g. `None`).

## Tests (write first) — `tests/llm/test_types.py`

- `test_response_assembler_cost_usd_number`: a `done` event with `cost_usd=0.25` → `raw_response["cost_usd"] == 0.25`.
- `test_response_assembler_cost_usd_none`: `cost_usd=None` → `"cost_usd" not in raw_response`.
- `test_response_assembler_cost_usd_bool_ignored`: `cost_usd=True` → absent.
- `test_response_assembler_cost_usd_int`: `cost_usd=1` → `1.0`.

## Commit message

`feat(llm): carry cost_usd from the done event into raw_response`
