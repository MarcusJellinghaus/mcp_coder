# Step 2: `ts` on tool events in `ResponseAssembler`

## LLM prompt

Read `pr_info/steps/summary.md` (design change 4) and this file. Implement step 2
only, test-first: create the new test file and adjust the two existing asserts,
then change `ResponseAssembler.add`. One commit for the step.

## WHERE

- `src/mcp_coder/llm/types.py` — `ResponseAssembler.add`, `StreamEvent` docstring
- `docs/configuration/mlflow-integration.md` — "Artifacts" entry for `step_N_tool_trace.json`
- Tests: new `tests/llm/test_types_tool_event_times.py`; `tests/llm/test_types.py`

## WHAT

No new public names. `add(self, event: StreamEvent) -> None` keeps its signature.
`types.py` stays standard-library only: import `timezone` next to `datetime`.

## HOW

At the top of `add`, before the `_raw_events` append:

```python
if event_type in ("tool_use_start", "tool_result"):
    # Copy: the caller's dict (live consumers, iCoder session log) stays unstamped
    event = {**event}
    event.setdefault("ts", datetime.now(timezone.utc).isoformat())
```

The existing code then appends this same `event` object to `_raw_events` and
`_tool_trace`; nothing else changes.

## ALGORITHM

```
event_type = event.get("type")
if event_type is a tool event: event = shallow copy; setdefault ts = now UTC ISO
append event to _raw_events unless transient
... existing branches; tool events append the same object to _tool_trace
```

## DATA

`raw_response["events"]` and `raw_response["tool_trace"]` entries for
`tool_use_start` / `tool_result` carry `"ts": "<aware UTC ISO 8601>"` — the time
the assembler received them. `done`, `error`, `text_delta` etc. are not stamped.

## Tests (write first)

New `tests/llm/test_types_tool_event_times.py`:
- `tool_use_start` and `tool_result` in `tool_trace` have a `ts` that parses with
  `datetime.fromisoformat` and has `utcoffset() == timedelta(0)`.
- The same object is stored in both lists: `events[i] is tool_trace[j]`.
- The caller's dict is unchanged (`"ts" not in original`).
- An event that already has `ts` keeps its value.
- `text_delta` and `done` events in `events` have no `ts`.

`tests/llm/test_types.py`: in `test_tool_use_start_accumulated` and
`test_tool_result_accumulated`, add `"ts": ANY` (`unittest.mock.ANY`) to the
expected dicts. Nothing else changes in that file.

## Docs

- `StreamEvent` docstring: a short paragraph on `ts` — set by `ResponseAssembler`
  on its stored copy of `tool_use_start` / `tool_result` (aware UTC ISO, time
  received, never overwritten); absent from live streams and the iCoder session log.
- `mlflow-integration.md`, `step_N_tool_trace.json` entry: each streamed tool event
  carries `ts`; the Copilot and langchain blocking paths of `prompt_llm` bypass the
  assembler and have no event times; Claude's trace holds only `tool_use_start`
  until tool results are mapped from its stream.
