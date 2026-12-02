# Step 4 — `tools/mlflow/_mlflow_reader.py`: DB, runs, steps, sources

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_4.md`.
> TDD: write the fixture helpers and the two reader test files first, then the
> module. Run pylint, pytest (fast unit markers from the summary), mypy, ruff
> check and format_code; everything must pass. Make exactly one commit for this
> step.

Precondition: `tools/mlflow/_mlflow_trace.py` exists (step 3). If it doesn't, write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- `tools/mlflow/_mlflow_reader.py` — new. Imports `from _mlflow_trace import ...  # type: ignore[import-not-found]` and `from mcp_coder.utils.user_app_data import get_user_app_data_dir`.
- `tests/tools/mlflow/conftest.py` — new: inserts `tools/mlflow` into `sys.path`. Remove the now-redundant `sys.path` lines from `test_mlflow_trace.py`; keep its `importlib.import_module("_mlflow_trace")`.
- Tests load the reader with `importlib.import_module("_mlflow_reader")`, never a bare `import _mlflow_reader` / `import _mlflow_trace` (strict mypy reports `import-not-found`).
- `tests/tools/mlflow/mlflow_fixtures.py` — new helper module, not a conftest.
- `tests/tools/mlflow/test_mlflow_reader.py` — URIs, run lookup, NDJSON, steps.
- `tests/tools/mlflow/test_mlflow_reader_sources.py` — source order, statuses, output helpers.

## WHAT

```python
class SourceStatus(TypedDict):
    source: str      # "messages" | "stream_file" | "tool_trace"
    status: str      # "found" | "also present" | "missing" | "empty" | "unsupported shape (<kind>)"
    detail: str      # e.g. stream_file path, "relative path, not resolved"; "" otherwise
    unpaired: int    # unpaired tool_trace results (0 elsewhere)

class StepRecord(TypedDict):
    step: int
    prompt: str | None             # None: prompt file missing
    response: str | None           # response_data["text"]; None: no conversation
    conversation_error: str | None # "conversation artifact missing (step failed?)" | "conversation artifact unreadable"
    params: dict[str, Any]         # step_N_all_params.json or {}
    source: str | None             # name of the found source
    messages: list[dict[str, Any]] # Claude-style; [] when nothing found
    sources: list[SourceStatus]

def get_mlflow_db_path() -> Path
def artifact_dir(artifact_uri: str) -> tuple[Path | None, str | None]
def find_run(conn: sqlite3.Connection, prefix: str) -> tuple[dict[str, Any] | None, str | None]
def read_ndjson(path: Path) -> list[dict[str, Any]] | None
def read_run_steps(artifact_uri: str) -> tuple[list[StepRecord], str | None]
def read_step(conv_dir: Path, step: int) -> StepRecord
def format_sources(record: StepRecord) -> list[str]
def source_summary(records: list[StepRecord], run_problems: list[str]) -> list[str]
```

## HOW

- `get_mlflow_db_path`: the existing per-script logic, with `read_text(encoding="utf-8")`. It replaces every per-script copy in steps 5–9.
- `find_run` returns `{run_id, name, start_time, end_time, artifact_uri, status, experiment_name, lifecycle_stage}`. The query is `runs JOIN experiments` with `WHERE run_uuid LIKE ?` and a bound parameter.
- Module docstring: the source order, and that `step_N_tool_trace.json` is not a source (it duplicates the inline `tool_trace`).

## ALGORITHM

```
artifact_dir: p = urlparse(uri); s = p.scheme
  s == "file": path = unquote(p.path); drop leading "/" before "X:"   (file:///C:/...)
  s == "" or (len(s) == 1 and s.isalpha()): path = uri                 (scheme-less / C:/...)
  else: return None, f"unsupported artifact URI ({s})"
  return (Path(path), None) if Path(path).is_dir() else (None, "artifact directory missing")
find_run: rows = query; active = lifecycle_stage == "active"
  1 active -> (run, None); >1 -> (None, "ambiguous prefix ... matches: id1, id2")
  0 active, some deleted -> (None, "prefix matches only deleted runs: ..."); none -> (None, "No run found matching ...")
read_ndjson: missing -> None; text = read_bytes().decode("utf-8", errors="replace")
  for line: skip blank / json error / non-dict; return list
read_run_steps: base, problem = artifact_dir(uri); if problem: return [], problem
  conv = base / "conversation_data"; steps = sorted({int(n) for step_(\d+)_(prompt.txt|conversation.json)})
  if steps: return [read_step(conv, n) for n in steps], None
  if (conv / "conversation.json").exists(): return [legacy step 0, prompt = data["prompt"]], None
  return [], "no conversation artifacts"
read_step sources (raw = conversation["response_data"]["raw_response"]):
  1 messages: absent -> missing; shape claude -> found; [] -> empty; else unsupported shape (<kind>)
  2 stream_file: if found: "also present" if absolute file exists else missing(detail)
     else: absent -> missing; relative -> missing("relative path, not resolved"); not on disk -> missing(path)
     else items = read_ndjson; shape claude -> found (+ init_message(raw["system"]) if not has_init); [] -> empty; else unsupported
  3 tool_trace: absent -> missing; found already -> also present; [] -> empty
     else msgs, unpaired = trace_to_messages; msgs or unpaired > 0 -> found(unpaired)
          else unsupported shape (unknown)
```

A `tool_trace` holding only unpaired `tool_result` events yields no messages but is `found`, with `N unpaired results` in the source line, never `unsupported shape (unknown)`.

The legacy pre-#601 `conversation_data/conversation.json` is read with the same `_sources(raw, step=0)` helper, which `read_step` uses too.

## DATA

- `format_sources(record)` → lines such as:
  - `"  messages: missing"`
  - `"  stream_file: found (/abs/path.ndjson)"`
  - `"  tool_trace: found, 2 unpaired results"`
  - plus `"  prompt: missing"` / the `conversation_error` line when set.
- `source_summary(records, run_problems)` → for example `"Sources over 12 steps: messages found 3, stream_file found 7, stream_file missing 2, tool_trace found 2, ..."`, then one line per distinct run problem with its count, e.g. `"  artifact directory missing: 4 runs"`, and `"  conversation artifact missing (step failed?): 1 step"`.

## Test fixtures — `tests/tools/mlflow/mlflow_fixtures.py`

```python
def make_db(tmp_path: Path) -> Path
def add_run(db: Path, run_id: str, artifact_uri: str, *, lifecycle_stage: str = "active",
            start_time: int = 1, name: str = "run", status: str = "FINISHED",
            params: dict[str, str] | None = None, tags: dict[str, str] | None = None) -> None
def write_step(conv_dir: Path, step: int, raw_response: dict[str, Any] | None,
               prompt: str | None = "prompt", text: str = "answer") -> None   # raw_response None: no conversation file
def write_ndjson(path: Path, lines: list[Any], tail: bytes = b"") -> Path
def claude_messages() -> list[dict[str, Any]]   # init + tool_use + tool_result (+ tool_use_result) + result with permission_denials
```

- `make_db` creates the tables `experiments(experiment_id, name, artifact_location, lifecycle_stage)`, `runs(run_uuid, experiment_id, name, status, start_time, end_time, artifact_uri, lifecycle_stage)` and `params` / `metrics` / `tags(key, value, run_uuid)`, plus one experiment row.
- Artifact URIs come from `tmp_path.as_uri()`. `stream_file` paths are built from `tmp_path`.

## Tests (write first)

`test_mlflow_reader.py`:
- `artifact_dir`:
  - `file:` URI with a percent-encoded space (`tmp_path / "a b"`);
  - a scheme-less absolute path (`str(tmp_path)`);
  - `s3://bucket/x` → `unsupported artifact URI (s3)`;
  - a missing directory → `artifact directory missing`;
  - `C:/does/not/exist` → `artifact directory missing`, not unsupported.
- `find_run`: unique prefix; ambiguous prefix (error lists both ids); prefix matching only deleted runs (error says deleted and lists them); no match.
- `read_ndjson`:
  - missing → `None`; empty file → `[]`;
  - skips a non-JSON line, a non-object line (`[1]`) and a truncated last line;
  - a truncated UTF-8 tail (`b"\xe2\x82"`) does not raise.
- Steps:
  - `step_9` and `step_10` come back numerically ordered;
  - prompt only → `conversation_error` "conversation artifact missing (step failed?)", `response is None`;
  - conversation only → `prompt is None` and the conversation is read;
  - legacy `conversation.json` → step 0 with its `"prompt"`;
  - `params` loaded.

`test_mlflow_reader_sources.py`:
- Claude `messages` found → `stream_file` (existing file) and `tool_trace` "also present"; the stream file is not parsed (write invalid content and assert still `also present`).
- langchain `messages` → `unsupported shape (langchain)` and falls through to `stream_file` found.
- copilot `messages` → `unsupported shape (copilot)`.
- empty `messages` `[]` → `empty`, falls through.
- `stream_file` found → init synthesised from `raw_response["system"]` when the file has none; not duplicated when present.
- `stream_file` missing (absolute, not on disk) → `missing` with the stored path; falls through to `tool_trace`.
- relative `stream_file` → `missing`, detail `relative path, not resolved`.
- copilot NDJSON `stream_file` → `unsupported shape (copilot)`; empty file → `empty`.
- `tool_trace` found with `unpaired` counted; `tool_trace` in both entry shapes.
- `tool_trace` with only two unpaired `tool_result` events → `found`, `unpaired == 2`, `messages == []`; `format_sources` shows `tool_trace: found, 2 unpaired results`.
- No sources at all → three `missing`, `messages == []`.
- `format_sources` and `source_summary` text contain each status and count.

## Commit message

`feat(tools/mlflow): add _mlflow_reader with source order and step records`
