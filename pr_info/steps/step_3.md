# Step 3 — `tools/mlflow/_mlflow_trace.py`: shapes, `tool_trace` → messages, pairing

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_3.md`.
> TDD: write `tests/tools/mlflow/test_mlflow_trace.py` first, then the module.
> The module does no I/O. Run pylint, pytest (fast unit markers from the
> summary), mypy, ruff check and format_code; everything must pass. Make exactly
> one commit for this step.

## WHERE

- `tools/mlflow/_mlflow_trace.py` — new, no imports from `src/`
- `tests/tools/mlflow/test_mlflow_trace.py` — new. It puts `tools/mlflow` on `sys.path` the way `test_extract_permission_events.py` does, then loads the module with `_mlflow_trace = importlib.import_module("_mlflow_trace")` (not a bare `import`, which strict mypy reports as `import-not-found`), as the existing tool tests do. Step 4 moves the `sys.path` insert into a conftest.

## WHAT

```python
Message = dict[str, Any]

def detect_shape(items: list[Any]) -> str:
    """'empty' | 'claude' | 'copilot' | 'langchain' | 'unknown'."""

def has_init(messages: list[Message]) -> bool:
    """True when a {"type": "system", "subtype": "init"} message is present."""

def init_message(system: Any) -> Message | None:
    """Synthesised system init message from raw_response["system"] (dict) or None."""

def trace_to_messages(trace: list[Any], step: int) -> tuple[list[Message], int]:
    """Claude-style messages from a tool_trace, plus the count of unpaired results."""
```

Private helpers: `_tool_use_message(call_id, name, args)`, `_tool_result_message(call_id, result, is_error)`, `_pop_open(open_calls, event)`.

## HOW

Module docstring:
- shape detection is by entry shape, not by provider;
- pairing copies the semantics of `stream_renderer.pop_pending_tool`, with a `tool_use_id` step added in front;
- `tool_call_id` is never used for pairing.

## ALGORITHM

```
detect_shape: [] -> "empty"; dicts = [i for i in items if isinstance(i, dict)]
  any(type in {assistant,user} and isinstance(message, dict)) -> "claude"
  any("." in str(type)) -> "copilot"
  dicts == items and all({"type","data"} <= keys and type in {human,ai,tool,system}) -> "langchain"
  else "unknown"
trace_to_messages: open = []; out = []; unpaired = 0; n = 0
  for e in trace (dicts only):
    if e.type == "tool_use_start": n += 1; cid = e.tool_use_id or e.tool_run_id or f"trace-{step}-{n}"
        out += assistant(cid, e.name, e.args); open.append({cid, use_id, run_id, name})
    elif e.type == "tool_result": call = _pop_open(open, e); if call is None: unpaired += 1
        else out += user(call.cid, e.get("output"), bool(e.get("is_error")))
    elif "name" in e and "args" in e and "type" not in e: n += 1; cid = f"trace-{step}-{n}"
        out += assistant(cid, e.name, e.args) + user(cid, e.get("result"), False)   # "" kept as ""
_pop_open: use_id = e.get("tool_use_id") or None -> first open with same use_id, if any
  run_id = e.get("tool_run_id") or None -> first open with same run_id, else None (unpaired)
  otherwise -> first open with same name, else None
```

An empty string counts as absent for both ids (`or None`).

## DATA

- Assistant: `{"type": "assistant", "message": {"content": [{"type": "tool_use", "id": cid, "name": name, "input": args}]}}`.
- User: `{"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": cid, "content": result, "is_error": bool}]}, "tool_use_result": result}`. `result` is any JSON value, stored as is.
- An unpaired call has no user message. A consumer reads that as "no result".
- `init_message({...})` → `{**system, "type": "system", "subtype": "init"}`; `None` when `system` is not a dict.

## Tests (write first) — `tests/tools/mlflow/test_mlflow_trace.py`

- `detect_shape`:
  - Claude list (`system` + `assistant` with dict `message`);
  - langchain `{type, data}` list;
  - copilot, including a top-level `tool.execution_complete` item without `data`;
  - unknown (`[{"foo": 1}]`);
  - `[]` → empty.
- Claude StreamEvents (no ids, no results): two `tool_use_start` → two assistant messages with ids `trace-3-1`, `trace-3-2` (step 3), no user messages, unpaired 0.
- Pairing:
  - by `tool_use_id` (hand-built fixture): two calls of the same name, results in reverse order → each result lands on its own id;
  - by `tool_run_id`: langchain events where `tool_call_id` differs from `tool_run_id` → paired by run id, never by `tool_call_id`;
  - a `tool_run_id` that matches no open call → unpaired 1, the open call stays without a result;
  - empty `tool_run_id` `""` → falls back to the name;
  - name FIFO: two calls `a`, `a`, then two results named `a` → the oldest is paired first.
- An unpaired call → assistant message only.
- An unpaired result: a copilot result whose `name` is a `toolId` → unpaired 1.
- A non-string result (list and dict) is stored as is in `content` and `tool_use_result`; `is_error=True` is carried.
- langchain blocking `{name, args, result}` entries, including `result == ""` kept as `""`, produce assistant + user pairs.
- `init_message` with a dict and with `None`; `has_init` true/false.

## Commit message

`feat(tools/mlflow): add _mlflow_trace for shape detection and tool_trace pairing`
