# Step 4 — Archived stream-file URL in `step_N_all_params.json` + docs

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_4.md`.
> TDD: write the tests first, then the code. Keep it minimal. Run format, mypy, ruff,
> the targeted unit tests for `tests/llm/`, `run_lint_imports_check` and `run_tach_check`. One commit.

## WHERE

- `src/mcp_coder/llm/mlflow_conversation_logger.py` — new private helper `_archived_stream_url`;
  phase 2 sets `metadata["stream_file_url"]` before `log_conversation`.
- `tests/llm/test_mlflow_run_tags.py` — add URL tests (same env hygiene as step 3).
- `docs/configuration/mlflow-integration.md` — document the new step fields and run tags.

## WHAT

```python
def _archived_stream_url(response_data: dict[str, Any]) -> str | None:
    """Jenkins artifact URL of the response's stream file archived under WORKSPACE, else None.

    Reads raw_response["stream_file"] itself; never raises (also for a raw_response
    that is not a dict).
    """
```

## HOW

- Imports: `from urllib.parse import quote` (plus `os`, `Path` from step 3).
- Phase 2, success branch, before `log_conversation`:
  `metadata["stream_file_url"] = _archived_stream_url(result["response_data"])`.
  The `raw_response` / `stream_file` lookup happens inside the helper's guard, so a malformed
  response can never skip `log_conversation` or `end_run`. The existing `tool_trace` lookup
  after `log_conversation` (`.get("raw_response", {}).get("tool_trace")`) has the same flaw;
  guard it the same way (`raw if isinstance(raw, dict) else {}`) so `end_run` is reached.
  `step_params` (step 2) already writes `stream_file_url`.
- Compare resolved, case-folded path parts — not `os.path.normcase` (no-op on Linux).

## ALGORITHM

```
build_url, workspace = os.environ.get("BUILD_URL"), os.environ.get("WORKSPACE")
raw = response_data.get("raw_response")
stream_file = raw.get("stream_file") if isinstance(raw, dict) else None
if not (isinstance(stream_file, str) and stream_file and build_url and workspace): return None
try: file_parts = Path(stream_file).resolve().parts; ws_parts = Path(workspace).resolve().parts
except (OSError, ValueError): return None
n = len(ws_parts)
if len(file_parts) <= n or [p.casefold() for p in file_parts[:n]] != [p.casefold() for p in ws_parts]: return None
return f"{build_url}artifact/{quote('/'.join(file_parts[n:]))}"   # BUILD_URL ends with "/"
```

## DATA

e.g. `WORKSPACE=C:\Jenkins\workspace\Windows-Agents\Executor@3`,
stream file `C:\Jenkins\workspace\Windows-Agents\Executor@3\repo\logs\claude-sessions\x.ndjson`,
`BUILD_URL=https://jenkins/job/Windows-Agents/job/Executor/2935/` →
`https://jenkins/job/Windows-Agents/job/Executor/2935/artifact/repo/logs/claude-sessions/x.ndjson`.

## Tests (write first)

Build paths from `tmp_path.resolve()`; delenv/setenv all of `JOB_NAME`, `BUILD_NUMBER`,
`BUILD_URL`, `WORKSPACE`, `EXECUTOR_NUMBER`. Call the helper with a response dict,
`{"raw_response": {"stream_file": str(path)}}`.

- file under `WORKSPACE` → expected URL with `/` separators;
- same with `WORKSPACE` given in other letter case (`str(ws).upper()` / `.swapcase()`) → same URL;
- file outside `WORKSPACE` → `None`;
- `BUILD_URL` or `WORKSPACE` unset, no `stream_file`, or `raw_response` missing / not a dict
  (e.g. `None`, a string) → `None`;
- `mlflow_conversation` (mocked logger, env set, response with
  `raw_response={"stream_file": <path under ws>}`): `log_conversation` metadata has the URL;
  without env → `stream_file_url` is `None`.
- `mlflow_conversation` with env set and a response whose `raw_response` is not a dict
  (e.g. `None`): `log_conversation` is still called (metadata `stream_file_url` `None`) and
  `end_run("FINISHED", ...)` is still called.
- Adjust the phase-2 metadata expectations in `tests/llm/test_mlflow_conversation_logger.py`:
  on success the metadata now also carries `"stream_file_url": None` (env unset).

## Docs

`docs/configuration/mlflow-integration.md` (section around line 170):
- `step_N_all_params.json` holds `workflow`, `step_name`, `branch_name`, `prompt_length`,
  `stream_file_url`; written before the LLM call and rewritten after it (failed steps keep it).
- New-run tags: `workflow`, `repo`, `issue_number`, `branch_name`, `mcp_coder_version`, and on
  Jenkins `ci.job_name`, `ci.build_number`, `ci.build_url`, `ci.executor`; a resumed session keeps
  its run's tags. Workflow = the CLI command name with spaces as `-`.
