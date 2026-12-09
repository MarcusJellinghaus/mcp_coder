# Step 11 — Self-time timeline in `build_timeline.py` + README

## LLM prompt

> Read `pr_info/steps/summary.md` (design change 5) and implement
> `pr_info/steps/step_11.md`. Tests first, then the functions and the `main`
> wiring. Use the MCP tools only. Run mypy, ruff, the targeted pytest for
> `tests/tools/workflow_timing/` (unit filter from CLAUDE.md) and the
> formatter. Before finishing, run the full unit suite once (CLAUDE.md). This
> step is one commit.

## WHERE

- `tools/workflow_timing/build_timeline.py`
- `tools/workflow_timing/README.md`
- New: `tests/tools/workflow_timing/test_build_timeline.py`

If #1658 has already merged (`build_timeline.py` uses `client.get_build`
instead of `jenkins_handle`), keep its build/artifact code unchanged and only
add what this step describes.

## WHAT

```python
CONTAINMENT_TOLERANCE_S = 0.1
Interval = tuple[float, float]

def covered_seconds(intervals: list[Interval], lo: float, hi: float) -> float:
    """Length of the union of ``intervals`` clipped to ``[lo, hi]``."""

def uncovered(intervals: list[Interval], lo: float, hi: float) -> list[Interval]:
    """Parts of ``[lo, hi]`` that no interval covers, in order."""

def phase_rows(phases: list[PhaseSpan], llm: list[Interval]) -> list[tuple[PhaseSpan, int, float]]:
    """Each phase with its nesting depth and self-time."""
```

## HOW

- `p` contains `q` when `q.start >= p.start - TOL`, `q.end <= p.end + TOL`
  and `q` is strictly shorter than `p` (no mutual containment).
- Self-time of `p` = `(p.end - p.start)` minus `covered_seconds(inner, p.start, p.end)`,
  `inner` = intervals of the phases `p` contains + all LLM turns (clipped by
  `covered_seconds`); `max(0.0, …)`. Descendants are included through the
  union, so no parent pointers are needed.
- Depth = number of phases that contain `p`.
- `main()`:
  1. `console = client.get_console_output(job, args.build)` with
     `job = resolve_job(args.jenkins_job)`; `phases = phase_spans(console)`
     (import `phase_spans` from `_sources`).
  2. Rows: LLM turns (as today), one row per phase
     `"  " * depth + f"phase {name}[ step={step}] {status} self {_fmt(self_s)}"`,
     server check spans (as today), and, when phases exist,
     "pipeline time" `[build start, first phase start]` and
     `[last phase end, build end]`, plus "unexplained" rows from
     `uncovered(phase intervals + LLM intervals, first, last)` that are
     `>= --min-gap`.
  3. Without phase lines keep today's gap rows ("outside LLM …") and print
     `"No phase lines in the console (INFO log level needed)"`.
  4. Summary line: build = pipeline before + phase self-time total + LLM turns
     + unexplained + pipeline after (each formatted with `_fmt`).

## ALGORITHM

```
phases = phase_spans(console); llm = [(t0, t0 + wall) for each turn]
rows = phase_rows(phases, llm)            # depth + self-time per phase
first, last = min(p.start), max(p.end)
gaps = [g for g in uncovered([(p.start, p.end) for p in phases] + llm, first, last) if g[1]-g[0] >= min_gap]
print sorted events + phase rows + gaps + pipeline rows; print totals
```

## DATA

`phase_rows` → `list[(PhaseSpan, depth, self_s)]` in `phases` order.

## README (`tools/workflow_timing/README.md`)

- Sources table: add "Jenkins console (`get_console_output`)" → phase lines.
- New section "Phase lines": the two line formats, that they are INFO (hidden
  at OUTPUT level), `workflow=unknown` on hub threads, statuses incl.
  `unfinished` (a Jenkins abort on Windows kills the tree without SIGTERM),
  self-time definition, "pipeline time" before the first / after the last
  phase line, and that asctime is local time without zone — run
  `build_timeline.py` in the executor's time zone.
- Update the `build_timeline.py` row of the scripts table.

## Tests (`tests/tools/workflow_timing/test_build_timeline.py`) — write first

Import with `importlib.import_module("build_timeline")` and `_sources`
likewise; build `PhaseSpan`s directly.

1. `covered_seconds` with overlapping and disjoint intervals, clipping.
2. `uncovered` returns the holes in order; empty input → whole range.
3. `phase_rows`: outer `[0, 100]` with child `[10, 30]` and LLM turn
   `[40, 70]` → outer self 50, depth 0; child self 20, depth 1.
4. A child whose start came from the `duration_s` fallback and lies 0.05 s
   before the parent start still counts as contained.
5. Self-time is never negative (LLM turn covering the whole phase → 0).
6. Two sequential equal-length phases are not each other's children.

## Checks

mypy, ruff, pytest `tests/tools/workflow_timing/` (unit filter), formatter,
then the full unit suite once (CLAUDE.md).
