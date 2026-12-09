# Step 10 — `phase_spans`: parse phase lines from a Jenkins console log

## LLM prompt

> Read `pr_info/steps/summary.md` (line format) and implement
> `pr_info/steps/step_10.md`. Tests first, then the parser. Use the MCP tools
> only. Run mypy, ruff, the targeted pytest for `tests/tools/workflow_timing/`
> (unit filter from CLAUDE.md) and the formatter. This step is one commit.

## WHERE

- `tools/workflow_timing/_sources.py` (new code next to `server_check_spans`;
  do not touch `jenkins_handle` / `build_artifacts` — #1658 edits those)
- New: `tests/tools/workflow_timing/test_phase_spans.py`

## WHAT

```python
@dataclass(frozen=True)
class PhaseSpan:
    """One phase from the console: epoch seconds, status ok|error|exit|unfinished."""
    name: str
    start: float
    end: float
    status: str
    workflow: str
    step: str | None

def phase_spans(console_text: str) -> list[PhaseSpan]:
    """Pair the log_phase start/end lines of a console log into spans."""
```

## HOW

- Line regex (optional Timestamper prefix `[<ISO time>] `, then the asctime,
  then anything, then the phase fields):
  ```python
  _PHASE_LINE = re.compile(
      r"^(?:\[[^\]]*\] )?(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2},\d{3}) .*?\bphase=(\S+) event=(start|end)(.*)$"
  )
  ```
- asctime → `datetime.strptime(s, "%Y-%m-%d %H:%M:%S,%f").timestamp()`
  (local time, as `server_check_spans` does; the README tells the user to run
  in the executor's time zone).
- Fields after `event=`: `dict(kv.split("=", 1) for kv in rest.split())`.
- Module docstring: add one bullet for the console phase lines.

## ALGORITHM

```
open = defaultdict(list); spans = []; last = None
for line: m = match; skip if none; ts = parse(asctime); last = ts; f = fields
  start → open[name].append((ts, f))
  end   → s = open[name].pop()[0] if open[name] else ts - float(f["duration_s"])
          spans.append(PhaseSpan(name, s, ts, f["status"], f["workflow"], f.get("step")))
for name, stack in open: each (s, f) → PhaseSpan(name, s, last, "unfinished", f["workflow"], f.get("step"))
return sorted(spans, key=lambda p: (p.start, -p.end))
```

An end pairs with the **latest** open start of the same name.

## DATA

`list[PhaseSpan]`, sorted by start, longer first on ties.

## Tests (`tests/tools/workflow_timing/test_phase_spans.py`) — write first

Import as the other tool tests do:
`_sources = importlib.import_module("_sources")`.

Use one inline console sample containing:
- unrelated lines (plain text, a WARNING line, an MCP JSON line);
- lines with and without a Timestamper prefix
  (`[2026-12-08T10:00:00.123Z] 2026-12-08 11:00:00,123 - mcp_coder.workflow_utils.phase_log - INFO - phase=...`);
- nesting: `review_round step=1` containing `branch_status` and `commit`;
- the same name twice nested (`ci_wait` inside `ci_wait`) → inner end pairs
  with the inner start;
- an end line without a start (`duration_s=2.5`) → start = end − 2.5;
- a start without an end → `status="unfinished"`, end = last phase-line
  timestamp.

Assert names, statuses, steps, starts/ends (compute expected values with the
same `strptime(...).timestamp()`), and the sort order. Also: empty text → `[]`.

## Checks

mypy, ruff, pytest `tests/tools/workflow_timing/` (unit filter), formatter.
