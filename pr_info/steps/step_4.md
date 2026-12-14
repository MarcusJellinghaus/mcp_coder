# Step 4 — Per-build load: `services/issue_timeline/build_phases.py`

## LLM prompt

Read `pr_info/steps/summary.md` and this file. Implement only this step with
TDD: write `tests/services/issue_timeline/test_build_phases.py` first (fake
Jenkins client and fake log cache, installed with `monkeypatch` on the module
attributes as `tests/services/issue_timeline/test_load.py` does), then the
module. No Qt, no `hub` imports. Run the checks, then commit once.

## WHERE

- New: `src/mcp_coder/services/issue_timeline/build_phases.py`
- New: `tests/services/issue_timeline/test_build_phases.py`

## WHAT

```python
MIN_GAP_S = 20.0
PIPELINE = "pipeline time"
OUTSIDE_PHASES = "outside phases"
NO_PHASES_NOTICE = ("No phase lines in the archived mcp_coder_*.jsonl logs or the console"
                    " (the console needs INFO log level)")
RUNNING_NOTICE = ("No phase lines in the console yet (the console needs INFO log level);"
                  " the mcp_coder_*.jsonl log file is archived when the build ends")
LOCAL_ZONE_NOTE = "console times without Jenkins timestamps: read in this machine's time zone"
COLUMNS = ("Start", "End", "Duration", "What", "Status", "Self-time")

RowKind = Literal["phase", "pipeline", "outside"]

@dataclass(frozen=True)
class PhaseTimelineRow:
    kind: RowKind
    name: str                 # phase name, PIPELINE or OUTSIDE_PHASES
    start: datetime           # aware UTC
    end: datetime             # aware UTC
    depth: int = 0
    status: str | None = None # ok / error / exit / unfinished (phases only)
    step: str | None = None
    self_time: timedelta | None = None  # phases only; includes LLM time (no LLM intervals yet)

@dataclass(frozen=True)
class BuildPhases:
    build: BuildInfo
    now: datetime
    rows: tuple[PhaseTimelineRow, ...]   # sorted by start, longer first on ties
    source: str | None                   # "N mcp_coder log file(s)" / "console"; None on error
    outside_total: timedelta             # every gap, also those below MIN_GAP_S
    notes: tuple[str, ...]               # notice and time-zone note
    phases_error: str | None             # reason the phase part is missing

def load_build_phases(job_path: str, number: int, now: datetime) -> BuildPhases: ...
def row_cells(row: PhaseTimelineRow) -> tuple[str, str, str, str, str, str]: ...
def header_lines(phases: BuildPhases) -> list[str]: ...
def build_phases_text(phases: BuildPhases) -> str: ...
```

## HOW

- Imports: `create_jenkins_client` (`jenkins_operations.client`), `JenkinsError`
  (`client_base`), `open_log_cache` (`log_cache`), `BuildInfo`; from
  `jenkins_operations.phase_timeline`: `PhaseSpan`, `console_offset`,
  `jsonl_logs`, `phase_rows`, `pipeline_gaps`, `select_phases`; `format_duration`
  from `.render`. Call `create_jenkins_client` / `open_log_cache` through module
  attributes so tests can patch them.
- Requests per call: `get_build`, `get_build_artifacts`, one `download_artifact`
  per `mcp_coder_*.jsonl`, plus the console only when there is no such file.
- No artifact cache (cache paths are `.txt` per build and would collide with the console).

## ALGORITHM

```
client = create_jenkins_client(); build = client.get_build(job_path, number)   # raises: no build, nothing to show
running = build.status == "running"; start = build.timestamp.timestamp()
end = start + build.duration_ms / 1000 if build.duration_ms else now.timestamp()
try: texts = [client.download_artifact(job_path, number, p).decode("utf-8", errors="replace")
              for p in jsonl_logs(client.get_build_artifacts(job_path, number))]
     console = "" if texts else open_log_cache().get(job_path, number, not running, client.get_console_output)
     spans, source = select_phases(texts, console)
except JenkinsError as exc: -> BuildPhases(..., source=None, phases_error=f"Jenkins: {exc}")
except (KeyError, ValueError) as exc: -> phases_error=f"malformed phase line: {exc!r}"
if source == "console": shift each span (below); add LOCAL_ZONE_NOTE when console_offset is None
rows = phase rows (phase_rows(spans, [])) + pipeline rows + outside rows (holes >= MIN_GAP_S)
outside_total = sum of all holes; notes += RUNNING_NOTICE if running else NO_PHASES_NOTICE when no spans
```

Console time correction (`phase_spans` interpreted the naive asctime in this
machine's zone; `fromtimestamp` gives the asctime back):

```
offset = console_offset(console)
def fix(t): naive = datetime.fromtimestamp(t)
            aware = naive.replace(tzinfo=timezone(offset)) if offset is not None else naive.astimezone()
            return aware.timestamp()
spans = [dataclasses.replace(s, start=fix(s.start), end=fix(s.end)) for s in spans]
```

All maths runs on corrected epoch floats; convert to aware UTC with
`datetime.fromtimestamp(t, UTC)` when building the rows.

## Renderer

- `row_cells` (one cell per `COLUMNS` entry): Start and End as local
  `%H:%M:%S`; Duration `format_duration(end - start)`;
  What `"  " * depth + name` plus ` step=<s>` when set; Status or `""`;
  Self-time `format_duration(self_time)` or `""`.
- `header_lines`: `"<display_name or #number>  <status>"`, `"source: <source>"`
  (when set), each note, `phases_error` (when set), and
  `"outside phases: <format_duration(outside_total)>"` when there are phase rows.
- `build_phases_text`: `header_lines` then one `"  |  ".join(row_cells(row))`
  line per row.

## Tests

- jsonl artifacts: two files, each paired on its own (a name repeating across
  files gives two spans), source `"2 mcp_coder log file(s)"`; console not fetched.
- no jsonl artifact on a finished build → console via the cache with
  `finished=True`; running build → `finished=False`; source `"console"`.
- console with Timestamper prefixes: times corrected with the executor offset
  (assert aware UTC row times); without prefixes → `LOCAL_ZONE_NOTE`.
- running build, console without phase lines → `RUNNING_NOTICE`; finished
  build without phases → `NO_PHASES_NOTICE`.
- pipeline rows before/after; a 30 s gap gives an `outside` row, a 10 s gap
  none; `outside_total` counts both.
- depth and self-time of a nested phase; `unfinished` status of an open phase.
- malformed phase line (end without `status`) → `phases_error`, no rows.
- `JenkinsError` from the artifact list → `phases_error`; from `get_build` → raised.
- `row_cells` / `build_phases_text` produce the expected text for one row,
  including its end time.
