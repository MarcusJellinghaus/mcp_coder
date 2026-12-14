# Step 3 — `console_offset` and the "change both together" cross-references

## LLM prompt

Read `pr_info/steps/summary.md` and this file. Implement only this step with
TDD: tests for `console_offset` first, then the function. Add the two
cross-reference comments. `phase_spans` stays unchanged. Run the checks, then
commit once.

## WHERE

- `src/mcp_coder/jenkins_operations/phase_timeline.py` (add function + comment)
- `src/mcp_coder/workflow_utils/phase_log.py` (comment only)
- Tests: `tests/jenkins_operations/test_phase_timeline_spans.py` (add)

## WHAT

```python
def console_offset(text: str) -> timedelta | None:
    """The executor's UTC offset: Timestamper prefix minus asctime, rounded to 15 min.

    Uses the first console line that carries both an ISO ``Z`` Timestamper
    prefix (``[YYYY-MM-DDTHH:MM:SS(.fff)Z]``) and an asctime; ``None`` when no
    line does (no Timestamper, or a short ``[HH:MM:SS]`` prefix).
    """
```

## ALGORITHM

```
_STAMPED = re.compile(r"^\[(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?)Z\] "
                      r"(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2},\d{3}) ")
for line in text.splitlines():
    m = _STAMPED.match(line); if not m: continue
    utc = datetime.fromisoformat(m[1]); local = datetime.strptime(m[2], "%Y-%m-%d %H:%M:%S,%f")
    quarters = round((local - utc).total_seconds() / 900)
    return timedelta(minutes=15 * quarters)
return None
```

The offset is asctime minus UTC (e.g. `+1:00` for CET), the sign of a
`timezone` offset, so callers can use `timezone(offset)`.

## HOW

- Cross-reference in `phase_timeline.py`, above `PHASE_LOGGER`: the lines are
  written by `mcp_coder.workflow_utils.phase_log.log_phase`, and
  `PHASE_LOGGER` is that module's logger name; `jenkins_operations` cannot
  import `workflow_utils`, so the format is duplicated here — change both
  together (as `console_log.LABEL_CHANGE` says for its emitters).
- Cross-reference in `phase_log.py` (module docstring or above the
  `logger.info` calls): `jenkins_operations.phase_timeline` parses these lines
  and this logger name — change both together.

## DATA

`timedelta` (multiple of 15 min) or `None`.

## Tests

- CET line `[2026-12-08T10:00:00.000Z] 2026-12-08 11:00:00,000 - ...` → `+1 h`.
- a few seconds of skew (`10:00:02.900Z` vs `11:00:00,000`) still → `+1 h`.
- a negative zone (asctime earlier than UTC) → negative offset; a `+5:30` zone → `5 h 30 min`.
- no prefix, or a `[10:00:00]` prefix only → `None`; empty text → `None`.
- the first matching line wins; non-matching lines before it are skipped.
