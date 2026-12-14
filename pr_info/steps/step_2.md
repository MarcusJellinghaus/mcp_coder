# Step 2 — Shared read-only helpers and `find_build_runs` with typed reasons

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md`
> (issue #1839, Decisions 2, 3 and 8 step 2). Write the tests in
> `tests/llm/test_mlflow_reader.py` first, then the code in
> `src/mcp_coder/llm/mlflow_reader.py`. One commit.

## WHERE

- `src/mcp_coder/llm/mlflow_reader.py` (extend)
- `tests/llm/test_mlflow_reader.py` (extend)

## WHAT

```python
DB_TIMEOUT_S = 5.0
ProblemKind = Literal["not_configured", "not_sqlite", "db_missing", "db_locked",
                      "db_error", "no_runs", "artifacts_unreadable"]

@dataclass(frozen=True)
class StoreProblem:
    kind: ProblemKind
    message: str          # shown as is in the dialog

@dataclass(frozen=True)
class MlflowRun:
    run_id: str
    start_ms: int
    end_ms: int | None
    folder: Path          # the run's conversation_data folder

@dataclass(frozen=True)
class BuildRuns:
    store: str | None     # DB path (or the non-SQLite URI); None when not configured
    runs: tuple[MlflowRun, ...]   # sorted by start_ms
    problem: StoreProblem | None

def _sqlite_path(uri: str) -> Path | None: ...      # "sqlite:///x" -> Path(x).expanduser(), else None
def connect_ro(db: Path, timeout: float = DB_TIMEOUT_S) -> sqlite3.Connection: ...
def step_numbers(folder: Path) -> list[int]: ...    # sorted N of step_N_prompt.txt
def read_step_params(folder: Path, step: int) -> dict[str, Any]: ...  # step_N_all_params.json or {}
def read_tool_trace(folder: Path, step: int) -> list[Any]: ...        # step_N_tool_trace.json list or []
def find_build_runs(job_path: str, number: int) -> BuildRuns: ...
```

## HOW

- `connect_ro`: `sqlite3.connect(db.absolute().as_uri() + "?mode=ro", uri=True, timeout=timeout)`
  (`as_uri` needs an absolute path; a relative `sqlite:///` path resolves
  against the working directory; never an f-string `file:` URI — `#` in paths).
- `mlflow_db` uses `_sqlite_path`; `mlflow_steps` uses `connect_ro`,
  `step_numbers` and `read_step_params` (its rows stay the same).
- `_load_json` is generalised to `_read_json(path) -> Any` (None when missing
  / invalid); `read_step_params` / the conversation read keep "`{}` unless a
  dict", `read_tool_trace` "`[]` unless a list".

## ALGORITHM (`find_build_runs`)

```
try uri = load_mlflow_config().tracking_uri except ValueError as e -> not_configured (message includes e)
if not uri -> not_configured;  db = _sqlite_path(uri); if db is None -> not_sqlite (store=uri)
if not db.is_file() -> db_missing (store=str(db))
rows = connect_ro(db).execute(QUERY, (job_path, str(number)))  # sqlite3.Error: "locked" in msg -> db_locked, else db_error
if not rows -> no_runs ("no MLflow runs for this build in <db>")
per row r: base, why = artifact_dir(r.artifact_uri); folder = base / "conversation_data"
  base None or folder missing -> artifacts_unreadable, message names r.artifact_uri (and `why`)
```

```sql
SELECT r.run_uuid, r.start_time, r.end_time, r.artifact_uri
FROM runs r
JOIN tags j ON j.run_uuid = r.run_uuid AND j.key = 'ci.job_name' AND j.value = ?
JOIN tags b ON b.run_uuid = r.run_uuid AND b.key = 'ci.build_number' AND b.value = ?
WHERE r.lifecycle_stage = 'active'
ORDER BY r.start_time
```

The connection is always closed (`try/finally`). Every message names the
store path (or URI / artifact URI) it is about.

## Tests (first)

Fixture DB in `tmp_path` (tables `runs` with `end_time`, `tags`, `metrics`),
artifacts under `tmp_path`; patch `mlflow_reader.load_mlflow_config` to return
an `MLflowConfig` with the fixture URI.

- Several runs of one build are returned sorted by start; runs of another
  build number / job, and deleted runs, are not.
- `end_ms` is None for a run without `end_time`.
- Reasons: tracking URI None → `not_configured`; config raises `ValueError` →
  `not_configured` with the error text; `http://...` → `not_sqlite`; DB file
  missing → `db_missing`; `connect_ro` patched to raise
  `sqlite3.OperationalError("database is locked")` → `db_locked`; a file that
  is no MLflow DB (no `runs` table) → `db_error`; no matching run → `no_runs`
  with the DB path in the message; artifact folder missing →
  `artifacts_unreadable` with the artifact URI in the message.
- A DB path containing `#` opens the right file.
- `read_tool_trace` returns the list, `[]` for a missing file or a non-list.
- The moved `mlflow_steps` tests still pass.

## DATA

`BuildRuns` as above; `problem is None` means `runs` is non-empty and every
run's folder exists.
