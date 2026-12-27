# review-implementation review log 1

## Round 1 — 2026-12-27

**Findings**:

`src/mcp_coder/llm/types.py:143` — low — The `StreamEvent` docstring still says pairing falls back to name-FIFO only when a `tool_result` has no `tool_run_id`. Since `_read_run_id` also falls back to `tool_use_id`, this is now stale, and the issue lists this docstring for update.
`src/mcp_coder/llm/formatting/stream_renderer.py:60` — low — The `pop_pending_tool` Args entry still describes `run_id` as "The result's `tool_run_id`". It is now `tool_run_id` or else `tool_use_id`. The summary was updated but this Args line was not, and the issue lists `pop_pending_tool` for update.
`tools/mlflow/_source_mlflow.py:190` — low — Steps found only through `tool_trace` now produce denial events, but `step_duration_ms`, `step_total_cost_usd`, `step_input_tokens` and `step_output_tokens` (via `usage`, line 153) are still read only from the empty `result` message. They come out null even though `raw_response` carries `duration_ms`, `cost_usd` and `usage`.

**Decisions**:

tasks

- Update the `StreamEvent` docstring in src/mcp_coder/llm/types.py (around line 143): pairing falls back to name-FIFO only when a `tool_result` carries neither `tool_run_id` nor `tool_use_id`, because `_read_run_id` also falls back to `tool_use_id`.
- Update the `run_id` entry under Args in the `pop_pending_tool` docstring in src/mcp_coder/llm/formatting/stream_renderer.py (around line 60). It should say the value is the result's `tool_run_id`, or its `tool_use_id` when `tool_run_id` is missing, matching the updated summary.
- In tools/mlflow/_source_mlflow.py (around lines 153 and 190), when the `result` message is empty or missing for a step found only through `tool_trace`, take `step_duration_ms`, `step_total_cost_usd`, `step_input_tokens` and `step_output_tokens` from `raw_response` (`duration_ms`, `cost_usd`, `usage`) instead of leaving them null. Add a test that a tool_trace-only step gets these values from raw_response.

**Changes**:

applied
applied
applied
applied

## Round 2 — 2026-12-27

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
