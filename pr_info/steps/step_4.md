# Step 4 — `build_phases`: LLM rows, LLM-aware gaps and self-time, labels

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_4.md`
> (issue #1839, Decisions 6, 7, 9). Extend
> `tests/services/issue_timeline/test_build_phases.py` first, then
> `src/mcp_coder/services/issue_timeline/build_phases.py`. One commit.

## WHERE

- `src/mcp_coder/services/issue_timeline/build_phases.py`
- `tests/services/issue_timeline/test_build_phases.py`

## WHAT

```python
OUTSIDE_PHASES_AND_LLM = "outside phases and LLM"
RowKind = Literal["phase", "pipeline", "outside", "llm", "tool"]

@dataclass(frozen=True)
class PhaseTimelineRow:          # fields unchanged except:
    start: datetime | None       # None: tool call without ts, step logged before #1847
    end: datetime | None
    # self_time docstring: LLM time is excluded when the LLM part loaded

@dataclass(frozen=True)
class BuildPhases:               # existing fields unchanged, then:
    llm_error: str | None = None # why the LLM part is greyed
    llm_store: str | None = None # the MLflow store it was read from
    @property
    def llm_loaded(self) -> bool: return is_loaded(self.llm_error, self.llm_store)

def _rows(spans, start, end, llm: LlmPart) -> tuple[list[PhaseTimelineRow], float]: ...
def _with_llm(rows: list[PhaseTimelineRow], llm: LlmPart) -> list[PhaseTimelineRow]: ...
```

## HOW

- `from .build_llm import LlmPart, is_loaded, llm_intervals, load_llm_part, place`.
- "The LLM part loaded" is checked only through `build_llm.is_loaded`
  (`LlmPart.loaded` / `BuildPhases.llm_loaded`); no inline
  `error is None` / `store is not None` tests in this module.
- `load_build_phases`: right after `start` / `end` are computed,
  `llm = load_llm_part(job_path, number, end)`; both `failed(...)` and the
  normal return pass `rows=_with_llm(...)`, `llm_error=llm.error`,
  `llm_store=llm.store` (on the failed path the LLM rows are all top level).
- `_rows`: `intervals = llm_intervals(llm) if llm.loaded else []`, passed
  to `phase_rows` and `pipeline_gaps`; hole rows are named
  `OUTSIDE_PHASES_AND_LLM` when `llm.loaded`, else `OUTSIDE_PHASES`. Its sort key copes with the `Optional` types (phase,
  pipeline and outside rows always have times).
- `row_cells`: empty Start / End / Duration cells where a time is None.
- `header_lines`: an LLM line, then the remainder line with the constant:
  `f"{OUTSIDE_PHASES_AND_LLM if phases.llm_loaded else OUTSIDE_PHASES}: {...}"`.
  LLM line: `f"LLM steps: {llm_error}"` when greyed; when loaded
  `f"LLM steps: {n} from {llm_store}"`; none when both fields are None.

## ALGORITHM (`_with_llm`)

```
phases = [(r.start.ts, r.end.ts, r.depth) for r in rows if r.kind == "phase"]
groups = [[r] for r in rows]                      # existing rows, one group each
for step in llm.steps:
    depth = place(step.start.timestamp(), phases) if step.start else 0
    group = [llm row: name f"LLM {name}" + f" workflow={wf}", depth, status] + [tool rows at depth + 1]
timed groups sorted by (first.start, 0 if not LLM else 1, first.start - first.end); untimed LLM groups appended; flatten
```

Tool row: `kind="tool"`, `name=call.name`, `start=call.start`,
`end=call.start + call.duration` when both exist, else None.

## Tests (first)

- An autouse fixture patches `build_phases.load_llm_part` to return
  `LlmPart((), "LLM not configured", None)`, so no test reads the real
  `config.toml`. Existing tests keep their expectations;
  `test_artifact_list_error_is_phases_error` adds `llm_error`. Tests that use
  `r.start` / `r.end` as datetimes narrow the `Optional` first.
- Loaded LLM part (step inside `ci_wait`, step inside `implement` but outside
  `ci_wait`, step outside every phase, tool call without `ts`):
  - the inside step follows `ci_wait` at depth 2, its tool row at depth 3;
  - the outside step is a top-level row at its start position;
  - `ci_wait`'s self-time shrinks by the step inside `ci_wait`; `implement`'s
    self-time shrinks by the step inside `implement` but outside `ci_wait`
    only (`ci_wait` already covers the other); `outside_total` shrinks by the
    step outside every phase;
  - hole rows and the header read `outside phases and LLM`.
- Greyed LLM part: rows, self-time, `outside_total` and labels as in #1837;
  the header has `LLM steps: <reason>`.
- Phase part failed + loaded LLM part: LLM rows at top level, `phases_error` kept.
- Untimed step: row with empty time cells, after all timed rows.
- `OUTSIDE_PHASES_AND_LLM == "outside phases and LLM"`; `row_cells` of a row
  without times gives `""` for Start, End and Duration.

## DATA

`BuildPhases.rows` holds phase, pipeline, outside, llm and tool rows in table
order (LLM / tool rows have `self_time=None`, `step=None`).
