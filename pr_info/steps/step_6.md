# Step 6 — Footer segment: last bot cycle

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_6.md` only.
> Write the tests first, then the code. Run pylint, mypy, the fast pytest set;
> format; one commit.

## WHERE

- new `src/mcp_coder/hub/core/footer/launch_bot.py`
- `src/mcp_coder/hub/core/footer/__init__.py`
- new `tests/hub/core/footer/test_launch_bot.py`
- `tests/hub/core/footer/test_basic.py` (pinning)

## WHAT

```python
def render_launch_bot(snapshot: HubSnapshot) -> FooterItem | None:
    """Render the last bot cycle run: time and summary, or its error."""

LAUNCH_BOT_SEGMENT = FooterSegment("launch_bot", 40, render_launch_bot)

# footer/__init__.py
SEGMENTS = [LAST_FETCH, ENGINE_STATE, RATE_LIMIT_SEGMENT, LAUNCH_BOT_SEGMENT]
```

## HOW

Imports `CYCLE_NAME`, `BOT_SUMMARY` from `..cycles.launch_bot`. A local `_hhmm`
(local `HH:MM`, as in `footer/basic.py` and `footer/rate_limit.py`).

## ALGORITHM

```
state = snapshot.cycles.get(CYCLE_NAME)
if state is None or state.last_run is None: return None             # never ran
if state.last_error: return FooterItem(f"Bot {hhmm(last_run)} · error", state.last_error, Attention.YELLOW)
fact = snapshot.global_facts.get(BOT_SUMMARY)
summary = fact.value if fact is not None and fact.value else "ran"
return FooterItem(f"Bot {hhmm(last_run)} · {summary}")
```

The holder text ("lock held by coordinator", fallback "lock held by unknown holder")
comes from the cycle's summary (step 2). The `last_error` branch exists because the
engine keeps the previous run's summary when a run raises.

## DATA

`FooterItem(text, tooltip=None | last_error, attention=NONE | YELLOW)`.

## Tests (first)

- No `launch_bot` cycle state, or `last_run is None` → `None`.
- `last_run` + summary `"2 started"` → `Bot HH:MM · 2 started`.
- Summary `"lock held by coordinator"` and `"lock held by unknown holder"` → shown as is.
- `last_error` set → `Bot HH:MM · error`, tooltip = error, YELLOW.
- `test_basic.py::test_segments_registered_in_order`: four segments, ids
  `last_fetch`, `engine_state`, `rate_limit`, `launch_bot`.
