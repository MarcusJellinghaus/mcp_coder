# Step 2 — Timing tools read phase lines from the archived log files

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step
(`pr_info/steps/step_2.md`) with TDD: write the tests first, then the code, and
make all checks pass. One commit for the whole step. Step 1 is done; this step
uses only its file format (summary, "File name" and record keys).

## WHERE

- `tools/workflow_timing/_sources.py`
- `tools/workflow_timing/build_timeline.py`
- `tests/tools/workflow_timing/test_phase_spans.py`
- `tests/tools/workflow_timing/test_build_timeline.py`
- `tests/tools/workflow_timing/test_llm_timing.py`
- `tools/workflow_timing/README.md`

## WHAT

### `_sources.py` (standard library only)

```python
PHASE_LOGGER = "mcp_coder.workflow_utils.phase_log"

def _phase_event(line: str) -> tuple[float, str] | None:
    """Epoch seconds and the ``phase=...`` text of a console phase line or JSON phase record."""

def phase_spans(text: str) -> list[PhaseSpan]:   # unchanged signature; now reads both formats
```

### `build_timeline.py`

```python
NO_PHASES_NOTICE = (
    "No phase lines in the archived mcp_coder_*.jsonl logs or the console"
    " (the console needs INFO log level)"
)

def select_phases(
    jsonl_texts: list[str], console_text: str
) -> tuple[list[PhaseSpan], str]:
    """Phases of a build from its mcp_coder_*.jsonl logs, else from the console."""

def jsonl_logs(paths: list[str]) -> list[str]:
    """The build's archived mcp_coder_*.jsonl log files among its artifact paths."""

def is_mcp_server_log(path: str) -> bool:
    """Whether an artifact path is an MCP server log (not an mcp_coder_* log)."""
```

## HOW

- Split `_PHASE_LINE` into two regexes. Field parsing stays as it is now:
  - `_PHASE_LINE`: optional Timestamper prefix, the `asctime`, anything, then
    group 2 captures the text from `phase=` to the end of the line.
  - `_PHASE_FIELDS = re.compile(r"^phase=(\S+) event=(start|end)(.*)$")` is
    applied to that text, for console and JSON alike.
- `phase_spans` loop: call `ev = _phase_event(line)` and skip the line when it
  is `None`; otherwise match `_PHASE_FIELDS` on the text. When that match
  fails (no `event=start|end`, or an earlier unrelated `phase=` token), skip
  the line without raising. Set `last = ts` only after `_PHASE_FIELDS` has
  matched. This keeps today's single-regex behaviour: a line that is not a
  full phase line neither raises nor moves the end of `unfinished` spans.
  Everything below stays unchanged: start/end pairing, the `duration_s`
  fallback, `unfinished`, sorting.
- `server_check_spans`: add `"timestamp"` to its `skip` set.
- `build_timeline.main()`:
  - get `paths` before the phases;
  - download each path of `jsonl_logs(paths)` with `artifact_text`;
  - call `phases, source = select_phases(texts, client.get_console_output(job, args.build))`;
  - print `phase source: {source}` below the start/duration line.
- Pure path helpers (no I/O), used by `main()`:
  - `jsonl_logs(paths)`: `[p for p in paths if "/logs/mcp_coder_" in p and p.endswith(".jsonl")]`;
  - `is_mcp_server_log(path)`: `"/logs/mcp_" in path and "/logs/mcp_coder_" not in path`.
- MCP-server-log count at the end of `main()`: an artifact counts only if
  `is_mcp_server_log(p)`; `other` is the paths for which it is false. Keep the
  `/logs/mcp_tools_py_` filter of the server-span loop.
- Update the docstrings:
  - `_sources.py` module: the console and the archived `mcp_coder_*.jsonl` logs
    as phase sources.
  - `build_timeline.py` module, item 3: file first, else console. Only console
    `asctime` values are naive local time; the file's `timestamp` is aware UTC.

## ALGORITHM

`_phase_event`:
```
if line.startswith("{"):
    rec = json.loads(line) (JSONDecodeError → None); not a dict → None
    if rec.get("name") != PHASE_LOGGER or not str(rec.get("message", "")).startswith("phase="): None
    ts = rec.get("timestamp"); not a str → None
    dt = datetime.fromisoformat(ts) (ValueError → None)   # never a fixed strptime format
    dt.tzinfo is None → None                               # naive: zone unknown, ignore
    return dt.timestamp(), rec["message"]
m = _PHASE_LINE.match(line); return (strptime(m[1], "%Y-%m-%d %H:%M:%S,%f").timestamp(), m[2]) if m else None
```

`phase_spans` loop:
```
ev = _phase_event(line); None → skip
f = _PHASE_FIELDS.match(ev[1]); None → skip (no raise, `last` unchanged)
last = ev[0]; pair as today
```

`select_phases`:
```
if jsonl_texts:
    spans = [s for text in jsonl_texts for s in phase_spans(text)]   # pair per file, then combine
    return sorted(spans, key=lambda p: (p.start, -p.end)), f"{len(jsonl_texts)} mcp_coder log file(s)"
return phase_spans(console_text), "console"                         # never both
```

## DATA

- `PhaseSpan` is unchanged (epoch floats).
- `select_phases` returns `(spans sorted by start, longer first on ties, source label)`.

## Tests (write first)

`test_phase_spans.py`:

- JSON records, built with `json.dumps` and keys `asctime, levelname, name,
  message, timestamp`:
  - a start and an end with `timestamp` like `"2026-12-08T10:00:00+00:00"` and
    `"2026-12-08T10:00:02.500000+00:00"` pair into one span;
  - start and end equal `datetime(2026, 12, 8, 10, tzinfo=UTC).timestamp()` and
    that value + 2.5.
- These records are ignored:
  - a record of another logger whose message starts with `phase=`;
  - a phase-logger record whose message does not start with `phase=`;
  - a phase-logger record without `timestamp`;
  - a phase-logger record with a malformed `timestamp` (e.g. `"not-a-time"`);
  - a phase-logger record with a naive `timestamp` (e.g. `"2026-12-08T10:00:00"`);
  - a line that is not valid JSON.
- Console: a line with an `asctime` and `phase=x` but no `event=start|end` is
  ignored without raising, and does not move the end of an `unfinished` span
  (put it after the last full phase line and check that span's end).
- The existing console tests stay unchanged and must pass. This includes the
  JSON `Starting pytest check` line in `CONSOLE`, which must still be ignored.

`test_build_timeline.py`:

- Pairing per file:
  - file A has `ci_wait` start at t0 and end at t0+10;
  - file B has `ci_wait` start at t0+5 and no end;
  - `select_phases([A, B], "")` gives `(t0, t0+10, "ok")` and
    `(t0+5, t0+5, "unfinished")`, not a cross-file pair;
  - the source label names 2 files.
- Files present and the console has phase lines → the console is ignored.
- No files → the console spans, source `"console"`.
- Path helpers, with `paths` = one `repo/logs/mcp_coder_implement_20261214T101500Z_4242.jsonl`,
  one `repo/logs/mcp_tools_py_20261214.log` and one unrelated artifact
  (e.g. `repo/logs/claude-sessions/x.ndjson`):
  - `jsonl_logs(paths)` returns only the `mcp_coder_*.jsonl` path;
  - `is_mcp_server_log` is true only for the `mcp_tools_py_*.log` path.
- Update the notice assertion in
  `test_timeline_rows_without_phases_shows_notice_and_llm_gaps` to the new
  `NO_PHASES_NOTICE` text.

`test_llm_timing.py`: in `test_server_check_spans_pairs_start_and_completion`,
give the completion line a `timestamp` field and assert that `"timestamp"` is
not in `spans[0][3]`.

## Docs

`tools/workflow_timing/README.md`:

- Sources table: add a row for the archived `repo/logs/mcp_coder_<command>_<UTC>_<pid>.jsonl`
  files (INFO phase lines, aware UTC `timestamp`). Note that the MCP server
  logs row means `mcp_tools_py_*` only.
- `build_timeline.py` row: phases from the `mcp_coder_*.jsonl` logs, else from
  the console.
- "Phase lines":
  - an OUTPUT run has no phase lines in the console, but executor builds write
    them to the archived files;
  - files are paired per file and then combined (names such as `ci_wait` or
    `label` repeat across processes);
  - the console is used only when a build has no such file, never both;
  - the local-time-zone note applies to the console only.

## Commit

`feat(workflow_timing): read phase lines from archived mcp_coder log files`
