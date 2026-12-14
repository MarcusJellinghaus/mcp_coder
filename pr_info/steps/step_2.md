# Step 2 — Extract `pipeline_gaps`; `timeline_rows` uses it

## LLM prompt

Read `pr_info/steps/summary.md` and this file. Implement only this step with
TDD: write the tests for `pipeline_gaps` first, then the function, then switch
`timeline_rows` in `tools/workflow_timing/build_timeline.py` to it without
changing its output (its existing tests must pass unchanged). Update the tool
README. Run the checks, then commit once.

## WHERE

- `src/mcp_coder/jenkins_operations/phase_timeline.py` (add)
- `tools/workflow_timing/build_timeline.py` (`timeline_rows` uses it)
- `tools/workflow_timing/README.md`
- Tests: `tests/jenkins_operations/test_phase_timeline_rows.py` (add);
  `tests/tools/workflow_timing/test_build_timeline.py` unchanged.

## WHAT

```python
class PipelineGaps(NamedTuple):
    """Pipeline time and the holes between phases, as epoch intervals."""
    before: Interval | None   # (start, first phase start); None when first <= start
    after: Interval | None    # (last phase end, end); None when end <= last
    holes: list[Interval]     # parts of [first, last] covered by no phase and no llm interval

def pipeline_gaps(
    phases: list[PhaseSpan], llm: list[Interval], start: float, end: float
) -> PipelineGaps: ...
```

## ALGORITHM

```
if not phases: return PipelineGaps(None, None, [])
first = min(p.start for p in phases); last = max(p.end for p in phases)
before = (start, first) if first > start else None
after = (last, end) if end > last else None
holes = uncovered([(p.start, p.end) for p in phases] + llm, first, last)
return PipelineGaps(before, after, holes)
```

`timeline_rows` (phases branch) becomes:

```
gaps = pipeline_gaps(phases, llm, start, end)
append (*gaps.before, "pipeline time") / (*gaps.after, "pipeline time") when set
rows.extend((a, b, "unexplained") for a, b in gaps.holes if b - a >= min_gap)
summary: pipeline before/after = interval length or 0; unexplained = sum of all holes
```

The summary text must stay identical (`_fmt` already clamps negatives to 0, so
"0 when None" gives the same output as before).

## HOW

- `from typing import NamedTuple` in `phase_timeline.py`.
- `build_timeline.py` imports `pipeline_gaps` and drops `uncovered` from its
  import if no longer used there (it is still used in the no-phases branch —
  keep it then).
- README "Phase lines" section: say that the parser and the timeline maths live
  in `mcp_coder.jenkins_operations.phase_timeline` (shared with the hub's Build
  timeline dialog); the script keeps the labels, the min-gap filter and the
  LLM-turn / server-log parts.

## DATA

`PipelineGaps` as above; intervals are `(start, end)` epoch floats.

## Tests (`test_phase_timeline_rows.py`)

- phases inside the build: `before`, `after` and one hole returned.
- phases starting at / before the build start and ending at / after the end:
  `before` and `after` are `None`.
- an `llm` interval filling a hole removes it.
- holes are returned whatever their length (no min-gap filter here).
- empty `phases` → `PipelineGaps(None, None, [])`.
