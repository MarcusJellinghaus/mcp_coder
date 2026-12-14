"""Read-only raw-SQLite reader of mcp-coder's MLflow store.

Reads the SQLite DB and the local artifact folders named in mcp-coder's MLflow
config with ``sqlite3`` and plain file reads; never imports ``mlflow``.

- ``mlflow_steps`` lists the conversation steps of recent runs: the step params
  (workflow, step name, branch, archived stream-file URL, start/end time and
  status), the Claude session id, the run's tag values and whether a
  ``duration_ms`` metric exists. Not the conversation content.
- ``tool_timings`` gives each streamed tool call of a ``tool_trace`` its start
  time and, where a stamped result pairs with it, a duration. Results pair with
  calls through ``pop_open_call``. ``parse_ts`` accepts aware times only, so an
  aware time is never subtracted from a naive one.
- ``find_build_runs`` finds the runs of one Jenkins build by their
  ``ci.job_name`` / ``ci.build_number`` tags. When it cannot, it returns a
  ``StoreProblem`` whose message names the store or artifact URI concerned.

The DB is opened read-only with a lock timeout (``connect_ro``), so a reader
never blocks or changes the store that the MLflow logger writes.
"""

import json
import re
import sqlite3
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Literal
from urllib.parse import unquote, urlparse

from ..utils import load_mlflow_config

DB_TIMEOUT_S = 5.0

_STEP_FILE = re.compile(r"^step_(\d+)_prompt\.txt$")
_DRIVE_PATH = re.compile(r"^/[A-Za-z]:")
_SQLITE_PREFIX = "sqlite:///"

_BUILD_RUNS_QUERY = (
    "SELECT r.run_uuid, r.start_time, r.end_time, r.artifact_uri "
    "FROM runs r "
    "JOIN tags j ON j.run_uuid = r.run_uuid "
    "AND j.key = 'ci.job_name' AND j.value = ? "
    "JOIN tags b ON b.run_uuid = r.run_uuid "
    "AND b.key = 'ci.build_number' AND b.value = ? "
    "WHERE r.lifecycle_stage = 'active' "
    "ORDER BY r.start_time"
)

ProblemKind = Literal[
    "not_configured",
    "not_sqlite",
    "db_missing",
    "db_locked",
    "db_error",
    "no_runs",
    "artifacts_unreadable",
]


@dataclass(frozen=True)
class StoreProblem:
    """Why the MLflow runs of a build could not be read.

    Attributes:
        kind: The reason, for callers that branch on it.
        message: Text shown as is to the user; names the store path, URI or
            artifact URI concerned where there is one.
    """

    kind: ProblemKind
    message: str


@dataclass(frozen=True)
class MlflowRun:
    """One MLflow run of a build.

    Attributes:
        run_id: The run's ``run_uuid``.
        start_ms: Run start, epoch milliseconds.
        end_ms: Run end, epoch milliseconds; None while running or when the
            run was never ended.
        folder: The run's ``conversation_data`` artifact folder.
    """

    run_id: str
    start_ms: int
    end_ms: int | None
    folder: Path


@dataclass(frozen=True)
class BuildRuns:
    """The MLflow runs of one build, or why they could not be read.

    ``problem is None`` means ``runs`` is non-empty and every run's folder
    exists.

    Attributes:
        store: The DB path, or the tracking URI when it is not SQLite; None
            when MLflow is not configured.
        runs: The runs, sorted by ``start_ms``; empty when ``problem`` is set.
        problem: Why the runs could not be read, or None.
    """

    store: str | None
    runs: tuple[MlflowRun, ...]
    problem: StoreProblem | None


def _sqlite_path(uri: str) -> Path | None:
    """Return the DB path of a ``sqlite:///`` URI, None for any other URI."""
    if not uri.startswith(_SQLITE_PREFIX):
        return None
    return Path(uri[len(_SQLITE_PREFIX) :]).expanduser()


def mlflow_db() -> Path | None:
    """Locate the MLflow SQLite DB named in mcp-coder's config.

    Returns:
        The DB path, or None when the tracking URI is not ``sqlite:///``.
    """
    return _sqlite_path(load_mlflow_config().tracking_uri or "")


def connect_ro(db: Path, timeout: float = DB_TIMEOUT_S) -> sqlite3.Connection:
    """Open an SQLite DB read-only.

    The path goes through ``Path.as_uri`` so characters such as ``#`` or
    ``?`` in it are percent-encoded; a relative path resolves against the
    working directory.

    Args:
        db: The DB file.
        timeout: Seconds to wait for a lock before ``database is locked``.

    Returns:
        The open connection; the caller closes it.
    """
    return sqlite3.connect(
        db.absolute().as_uri() + "?mode=ro", uri=True, timeout=timeout
    )


def step_numbers(folder: Path) -> list[int]:
    """List the step numbers of a run's ``conversation_data`` folder.

    Steps are found by ``step_N_prompt.txt``, written before the LLM call, so
    steps that failed or timed out are included.

    Returns:
        The step numbers, ascending; empty when the folder is missing.
    """
    try:
        names = [path.name for path in folder.iterdir()]
    except OSError:
        return []
    numbers = []
    for name in names:
        match = _STEP_FILE.match(name)
        if match:
            numbers.append(int(match.group(1)))
    return sorted(numbers)


def _read_json(path: Path) -> Any:
    """Read a JSON file.

    Returns:
        The decoded value, or None when missing, unreadable or invalid.
    """
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _read_dict(path: Path) -> dict[str, Any]:
    """Read a JSON object file.

    Returns:
        The object, or ``{}`` when missing, unreadable or not an object.
    """
    data = _read_json(path)
    return data if isinstance(data, dict) else {}


def read_step_params(folder: Path, step: int) -> dict[str, Any]:
    """Read ``step_N_all_params.json``.

    Returns:
        The params, or ``{}`` when missing, unreadable or not an object.
    """
    return _read_dict(folder / f"step_{step}_all_params.json")


def read_tool_trace(folder: Path, step: int) -> list[Any]:
    """Read ``step_N_tool_trace.json``.

    Returns:
        The trace entries, or ``[]`` when missing, unreadable or not a list.
    """
    data = _read_json(folder / f"step_{step}_tool_trace.json")
    return data if isinstance(data, list) else []


def artifact_dir(artifact_uri: str) -> tuple[Path | None, str | None]:
    """Resolve a run's artifact URI to a local directory.

    Args:
        artifact_uri: A ``file:`` URI or a scheme-less local path
            (``C:/...`` counts as scheme-less).

    Returns:
        ``(directory, None)``, or ``(None, problem)`` when the scheme is not
        local or the directory does not exist.
    """
    parsed = urlparse(artifact_uri)
    scheme = parsed.scheme
    if scheme == "file":
        path = unquote(parsed.path)
        if _DRIVE_PATH.match(path):
            path = path[1:]
    elif scheme == "" or (len(scheme) == 1 and scheme.isalpha()):
        path = artifact_uri
    else:
        return None, f"unsupported artifact URI ({scheme})"
    directory = Path(path)
    if directory.is_dir():
        return directory, None
    return None, "artifact directory missing"


def mlflow_steps(since: float) -> list[dict[str, Any]]:
    """One row per MLflow conversation step in runs started after ``since``.

    Steps are listed from ``step_N_prompt.txt``, written before the LLM call,
    so steps that failed or timed out are included (``session_id`` None).

    Returns:
        Rows with ``run_id``, ``step``, ``session_id``, ``workflow``,
        ``step_name``, ``branch_name``, ``stream_file_url``, ``started_at``,
        ``ended_at``, ``status`` (from ``step_N_all_params.json``; the times
        are aware UTC ISO 8601 strings, None on steps logged before these
        fields existed), ``tags`` (the run's tag values by key) and whether a
        ``duration_ms`` metric was logged.
    """
    db = mlflow_db()
    if db is None or not db.is_file():
        return []
    conn = connect_ro(db)
    try:
        runs = conn.execute(
            "SELECT run_uuid, artifact_uri FROM runs "
            "WHERE lifecycle_stage='active' AND start_time >= ?",
            (int(since * 1000),),
        ).fetchall()
        tags: dict[str, dict[str, str]] = {}
        for run_id, key, value in conn.execute("SELECT run_uuid, key, value FROM tags"):
            tags.setdefault(run_id, {})[key] = value
        duration_runs = {
            r
            for (r,) in conn.execute(
                "SELECT DISTINCT run_uuid FROM metrics WHERE key='duration_ms'"
            )
        }
    finally:
        conn.close()

    rows: list[dict[str, Any]] = []
    for run_id, uri in runs:
        base, _ = artifact_dir(uri)
        folder = base / "conversation_data" if base is not None else None
        if folder is None or not folder.is_dir():
            continue
        for n in step_numbers(folder):
            params = read_step_params(folder, n)
            conv = _read_dict(folder / f"step_{n}_conversation.json")
            response = conv.get("response_data") or {}
            rows.append(
                {
                    "run_id": run_id,
                    "step": n,
                    "session_id": response.get("session_id"),
                    "workflow": params.get("workflow"),
                    "step_name": params.get("step_name"),
                    "branch_name": params.get("branch_name"),
                    "stream_file_url": params.get("stream_file_url"),
                    "started_at": params.get("started_at"),
                    "ended_at": params.get("ended_at"),
                    "status": params.get("status"),
                    "tags": tags.get(run_id, {}),
                    "has_duration_metric": run_id in duration_runs,
                }
            )
    return rows


def _problem(store: str | None, kind: ProblemKind, message: str) -> BuildRuns:
    """Build a ``BuildRuns`` that has no runs and carries a problem.

    Returns:
        The ``BuildRuns`` with ``StoreProblem(kind, message)``.
    """
    return BuildRuns(store=store, runs=(), problem=StoreProblem(kind, message))


def _query_build_runs(db: Path, job_path: str, number: int) -> list[Any]:
    """Query the active runs tagged with the build; ``sqlite3.Error`` propagates.

    Returns:
        ``(run_uuid, start_time, end_time, artifact_uri)`` rows, oldest first.
    """
    conn = connect_ro(db)
    try:
        return conn.execute(_BUILD_RUNS_QUERY, (job_path, str(number))).fetchall()
    finally:
        conn.close()


def find_build_runs(job_path: str, number: int) -> BuildRuns:
    """Find the MLflow runs of one Jenkins build.

    Runs match on the ``ci.job_name`` and ``ci.build_number`` tags; deleted
    runs are left out. Nothing is raised: every failure becomes a
    ``StoreProblem``.

    Args:
        job_path: The Jenkins job path, as logged in ``ci.job_name``.
        number: The build number.

    Returns:
        The runs sorted by start, or a problem: MLflow not configured, the
        store is not SQLite, the DB is missing, locked or unreadable, no run
        matches, or a run's ``conversation_data`` folder cannot be read.
    """
    try:
        uri = load_mlflow_config().tracking_uri
    except ValueError as exc:
        return _problem(None, "not_configured", f"MLflow config invalid: {exc}")
    if not uri:
        return _problem(None, "not_configured", "MLflow tracking URI not configured")
    db = _sqlite_path(uri)
    if db is None:
        return _problem(uri, "not_sqlite", f"MLflow store is not SQLite: {uri}")
    store = str(db)
    if not db.is_file():
        return _problem(store, "db_missing", f"MLflow DB missing: {db}")
    try:
        rows = _query_build_runs(db, job_path, number)
    except sqlite3.Error as exc:
        if "locked" in str(exc).lower():
            return _problem(store, "db_locked", f"MLflow DB locked: {db} ({exc})")
        return _problem(store, "db_error", f"MLflow DB unreadable: {db} ({exc})")
    if not rows:
        return _problem(store, "no_runs", f"no MLflow runs for this build in {db}")

    runs: list[MlflowRun] = []
    for run_id, start_ms, end_ms, artifact_uri in rows:
        base, why = artifact_dir(artifact_uri)
        folder = base / "conversation_data" if base is not None else None
        if folder is None or not folder.is_dir():
            reason = why or "conversation_data folder missing"
            return _problem(
                store,
                "artifacts_unreadable",
                f"MLflow artifacts unreadable: {artifact_uri} ({reason})",
            )
        runs.append(MlflowRun(run_id, start_ms, end_ms, folder))
    return BuildRuns(store=store, runs=tuple(runs), problem=None)


def pop_open_call(
    open_calls: list[dict[str, Any]], event: dict[str, Any]
) -> dict[str, Any] | None:
    """Remove and return the open call that ``event`` (a result) belongs to.

    Order: matching ``tool_use_id`` if one matches; then, when the result has
    a ``tool_run_id``, the call with that id or None; otherwise the oldest
    open call with the same name. Empty ids count as absent. ``tool_call_id``
    is never used: langchain reuses it across unrelated events.

    Args:
        open_calls: Open calls, oldest first, each with ``use_id``,
            ``run_id`` and ``name``; the match is removed from the list.
        event: The ``tool_result`` event.

    Returns:
        The matching call, or None when no open call matches.
    """
    use_id = event.get("tool_use_id") or None
    if use_id is not None:
        for i, call in enumerate(open_calls):
            if call["use_id"] == use_id:
                return open_calls.pop(i)
    run_id = event.get("tool_run_id") or None
    if run_id is not None:
        for i, call in enumerate(open_calls):
            if call["run_id"] == run_id:
                return open_calls.pop(i)
        return None
    name = event.get("name")
    for i, call in enumerate(open_calls):
        if call["name"] == name:
            return open_calls.pop(i)
    return None


def parse_ts(value: Any) -> datetime | None:
    """Parse an aware ISO 8601 time.

    Args:
        value: The logged value.

    Returns:
        The datetime, or None when ``value`` is not a string, is not ISO
        8601 or has no time zone (naive).
    """
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    return None if parsed.tzinfo is None else parsed


def tool_timings(trace: list[Any]) -> list[dict[str, Any]]:
    """List each streamed tool call with its start time and duration.

    Results pair with calls through ``pop_open_call``. A duration needs an
    aware ``ts`` on both the call and its paired result.

    Args:
        trace: The logged ``tool_trace`` entries; non-dicts are skipped.

    Returns:
        One ``{"name", "ts", "duration_s"}`` row per ``tool_use_start``, in
        trace order; ``duration_s`` is None when it cannot be computed.
    """
    open_calls: list[dict[str, Any]] = []
    rows: list[dict[str, Any]] = []
    for event in trace:
        if not isinstance(event, dict):
            continue
        kind = event.get("type")
        if kind == "tool_use_start":
            ts = event.get("ts")
            row: dict[str, Any] = {
                "name": event.get("name"),
                "ts": ts if isinstance(ts, str) else None,
                "duration_s": None,
            }
            rows.append(row)
            open_calls.append(
                {
                    "use_id": event.get("tool_use_id") or None,
                    "run_id": event.get("tool_run_id") or None,
                    "name": event.get("name"),
                    "row": row,
                }
            )
        elif kind == "tool_result":
            call = pop_open_call(open_calls, event)
            if call is None:
                continue
            start = parse_ts(call["row"]["ts"])
            end = parse_ts(event.get("ts"))
            if start is not None and end is not None:
                call["row"]["duration_s"] = (end - start).total_seconds()
    return rows
