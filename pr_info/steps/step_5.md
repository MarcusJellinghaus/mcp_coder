# Step 5 — Footer segment `sessions`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_5.md` only.
> Write the tests first, then the code. Run the checks listed in the summary
> (format, pylint, mypy, fast pytest, lint-imports); all must pass. Produce one
> commit for this step.

## WHERE

- New: `src/mcp_coder/hub/core/footer/sessions.py`
- Modified: `src/mcp_coder/hub/core/footer/__init__.py` (append `SESSIONS_SEGMENT`)
- New tests: `tests/hub/core/footer/test_sessions.py`
- Modified test: `tests/hub/core/footer/test_basic.py` (`SEGMENTS` list assertion)

## WHAT

```python
def render_sessions(snapshot: HubSnapshot) -> FooterItem | None:
    """Render sessions N / max of the last good cycle run, or the pause."""

SESSIONS_SEGMENT = FooterSegment("sessions", 40, render_sessions)
```

## HOW

- Reads `snapshot.global_facts.get(LAUNCH_CAPACITY)`,
  `snapshot.cycles.get(CYCLE_NAME)` and `snapshot.paused_until`.
- Local `HH:MM` as in `footer/basic.py` (`f"{when.astimezone():%H:%M}"`; a small
  local `_hhmm` like the other segments).

## ALGORITHM

```
state = snapshot.cycles.get(CYCLE_NAME); fact = snapshot.global_facts.get(LAUNCH_CAPACITY)
if fact is None and (state is None or state.last_run is None): return None
if snapshot.paused_until: text, attention = f"sessions paused until {hhmm(paused_until)}", YELLOW
elif fact and fact.value: text, attention = f"sessions {v.current} / {v.max_sessions}", NONE
else: text, attention = "sessions –", NONE
result = last_error if last_error else "rate-limited" if snapshot.paused_until else "ok"
tooltip = "Last cycle run: never" | f"Last cycle run: {hhmm(last_run)} — {result}" (+ " (running)" when running)
return FooterItem(text, tooltip, attention)
```

## DATA

`FooterItem(text, tooltip, attention)`, or `None` before the first run without a fact.

## Tests (write first; `make_snapshot` with `global_facts`, `cycles`, `paused_until`)

- No fact and no run → `None`.
- Fact `LaunchCapacity(2, 3)` → `"sessions 2 / 3"`; the tooltip has the
  last-run time and "ok".
- `paused_until` set with a fact → the text shows the pause, not N.
- Last run with an error → the tooltip shows the error.
- Last run without an error while `paused_until` is set (a rate-limited run
  returns a `CycleResult`, so `last_error` is `None`) → the tooltip says
  "rate-limited", not "ok".
- A run without a fact → `"sessions –"`.
- `footer.SEGMENTS` ends with `SESSIONS_SEGMENT`.
