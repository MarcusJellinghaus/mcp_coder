# Step 3 — `build_llm.py`: LLM steps, intervals and placement

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_3.md`
> (issue #1839, Decisions 4, 5, 6). Write
> `tests/services/issue_timeline/test_build_llm.py` first, then
> `src/mcp_coder/services/issue_timeline/build_llm.py`. This module must not
> import `build_phases`. One commit.

## WHERE

- Create `src/mcp_coder/services/issue_timeline/build_llm.py`
- Create `tests/services/issue_timeline/test_build_llm.py`

## WHAT

```python
NO_END_TIME = "no end time"

@dataclass(frozen=True)
class ToolCall:
    name: str
    start: datetime | None         # aware UTC from the call's ts
    duration: timedelta | None     # only where a stamped result pairs with it

@dataclass(frozen=True)
class LlmStep:
    name: str                      # step_name, else "step N"
    workflow: str | None
    start: datetime | None         # aware UTC; None for steps logged before #1847
    end: datetime | None
    status: str | None             # finished / failed / killed, NO_END_TIME when open
    tools: tuple[ToolCall, ...]

@dataclass(frozen=True)
class LlmPart:
    steps: tuple[LlmStep, ...]     # timed steps by start, then untimed in run/step order
    error: str | None              # the StoreProblem message
    store: str | None
    @property
    def loaded(self) -> bool: return is_loaded(self.error, self.store)

def is_loaded(error: str | None, store: str | None) -> bool: ...  # error is None and store is not None
def _tool_calls(trace: list[Any]) -> list[ToolCall]: ...
def load_llm_part(job_path: str, number: int, build_end: float) -> LlmPart: ...
def llm_intervals(part: LlmPart) -> list[Interval]: ...   # Interval from jenkins_operations.phase_timeline
def place(start: float, phases: list[tuple[float, float, int]]) -> int: ...
```

## HOW

- Imports: `find_build_runs`, `step_numbers`, `read_step_params`,
  `read_tool_trace`, `parse_ts`, `tool_timings` from `mcp_coder.llm.mlflow_reader`;
  `Interval` from `mcp_coder.jenkins_operations.phase_timeline`.
- Tool calls come from `step_N_tool_trace.json` through `_tool_calls`; a
  missing trace gives no tool calls. `_tool_calls`: the streamed calls from
  `tool_timings` (unchanged moved code), then langchain's blocking entries —
  dicts with `name` and `args` and no `type` (the shape `trace_to_messages`
  recognises) — in trace order as `ToolCall(name, None, None)` (Decision 5:
  listed by name without times). A trace holds one kind or the other.
- `is_loaded` is the one definition of "the LLM part loaded"; `LlmPart.loaded`
  and `BuildPhases.llm_loaded` (step 4) both call it.

## ALGORITHM

```
found = find_build_runs(job_path, number); if found.problem: return LlmPart((), found.problem.message, found.store)
for run in found.runs, n in step_numbers(run.folder): params = read_step_params(...)
  start, end = parse_ts(params started_at / ended_at)
  if start and not end:
    # a resumed run keeps the previous step's end_time, which can precede this start
    end = run.end_ms/1000 if run.end_ms and run.end_ms/1000 > start.timestamp() else build_end (as UTC)
    status = NO_END_TIME
  tools = _tool_calls(read_tool_trace(...))
    # streamed: ToolCall(name, parse_ts(ts), timedelta(seconds=d) if d is not None else None) per tool_timings row
    # blocking (no "type", has name + args): ToolCall(name, None, None)
steps = sorted(timed, key=start) + untimed;  return LlmPart(tuple(steps), None, found.store)
```

- `llm_intervals`: `(start.timestamp(), end.timestamp())` of every step with
  both times (overlaps are allowed; #1837's maths takes the union).
- `place`: among `phases` with `p_start <= start <= p_end`, the one with the
  largest depth → `depth + 1`; none → `0` (top level).

## Tests (first)

Patch `build_llm.find_build_runs` to return a `BuildRuns` whose runs point at
`tmp_path` folders with written `step_N_prompt.txt` / `step_N_all_params.json`
/ `step_N_tool_trace.json`.

- Steps with times: start / end / status / workflow / name read; steps of two
  runs merged and sorted by start.
- Step without times: start / end None, sorted after timed steps.
- Open step: ends at the run's `end_ms` when it is after the step's start;
  without one at `build_end`; with a run `end_ms` earlier than the step's
  start (resumed run) also at `build_end`; status `NO_END_TIME`.
- Tool calls: name only when no `ts`; start and duration when a stamped result
  pairs; none when there is no trace file.
- Tool calls from a langchain blocking trace (`{name, args, result}` entries
  without `type`): listed by name in trace order, start and duration None.
- `loaded`: True with a store and no error; False with an error, or with
  neither (default values).
- A `problem` gives `LlmPart((), message, store)`.
- `llm_intervals` skips untimed steps.
- `place`: innermost of two nested phases; a start outside every phase → 0.

## DATA

`LlmPart.loaded` (`is_loaded`) ⇔ the part loaded; times are aware UTC.
