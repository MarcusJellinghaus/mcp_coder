# Step 10 — Footer segments: executors / queue and CPU

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_10.md` only. Write the tests first, then the code. Run pylint, pytest (fast unit tests, `-n auto`), mypy and lint-imports via the MCP tools until all pass, format, and make one commit.

## WHERE

- New: `src/mcp_coder/hub/core/footer/jenkins.py`
- New: `tests/hub/core/footer/test_jenkins.py`
- Modified: `src/mcp_coder/hub/core/footer/__init__.py` (append both segments to `SEGMENTS`)
- Modified: `tests/hub/core/footer/test_basic.py` (the `SEGMENTS` assertions around line 127: add `EXECUTORS_SEGMENT`, `CPU_SEGMENT` and their ids `"executors"`, `"cpu"`)

## WHAT

```python
def render_executors(snapshot: HubSnapshot) -> FooterItem | None: ...
def render_cpu(snapshot: HubSnapshot) -> FooterItem | None: ...

EXECUTORS_SEGMENT = FooterSegment("executors", 40, render_executors)
CPU_SEGMENT = FooterSegment("cpu", 50, render_cpu)
```

## HOW

- Reads `snapshot.sources["jenkins"]` (`SourceState.last_error`, `last_ok`), `snapshot.global_facts[EXECUTORS]` and `[CPU]`.
- Local `HH:MM` like `footer/basic.py::_hhmm` (reuse by import).

## ALGORITHM

```
state = snapshot.sources.get("jenkins")
if state and state.last_error: text = f"Jenkins unreachable (last OK {hhmm(state.last_ok)})" if state.last_ok else "Jenkins unreachable"; YELLOW, tooltip = last_error
fact = global_facts.get(EXECUTORS); if fact is None: return None          # not polled yet
if fact.value is None: return FooterItem("Jenkins: not configured")
s = fact.value.summary; text = f"Executors {s.busy}/{s.total} · queue {s.queued}"
tooltip lines: "executor job busy: build #N waiting for an agent" (fact.value.waiting), "queue: N", "CPU 95 %" (CPU fact)
```

## DATA

- Executors: `FooterItem(text, tooltip, attention)`; `Attention.YELLOW` while unreachable, `NONE` otherwise.
- CPU: `FooterItem(f"CPU {value:.0f} %")`; `None` without a `CPU` fact.

## Tests (`make_snapshot(global_facts=..., sources=...)`)

- executors text and tooltip with and without a waiting build and queue
- not configured → "Jenkins: not configured", no attention
- unreachable with `last_ok` → "Jenkins unreachable (last OK HH:MM)"; never OK → "Jenkins unreachable"
- no fact and no error → `None`
- CPU text; no CPU fact → `None`
