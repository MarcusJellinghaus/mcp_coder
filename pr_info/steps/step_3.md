# Step 3 — Run tags on new MLflow runs

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_3.md`.
> TDD: write the tests first, then the code. Keep it minimal. Run format, mypy, ruff,
> the targeted unit tests for `tests/llm/`, `run_lint_imports_check` and `run_tach_check`. One commit.

## WHERE

- `src/mcp_coder/llm/mlflow_conversation_logger.py` — new private helpers `_run_tags`,
  `_mcp_coder_version`; tags passed to `start_run` on new runs.
- `tach.toml` — add `{ path = "mcp_coder.mcp_workspace_git" }` to the `mcp_coder.llm` module's
  `depends_on` (with a short comment: repo identifier and issue number for run tags).
- New: `tests/llm/test_mlflow_run_tags.py`.
- Modify: `tests/llm/test_interface_mlflow.py`, `tests/llm/test_mlflow_conversation_logger.py`
  (autouse `_run_tags` patch, see "Existing tests" below).

## WHAT

```python
_CI_ENV_TAGS = {
    "ci.job_name": "JOB_NAME",
    "ci.build_number": "BUILD_NUMBER",
    "ci.build_url": "BUILD_URL",
    "ci.executor": "EXECUTOR_NUMBER",
}

def _mcp_coder_version() -> str: ...
def _run_tags(metadata: dict[str, Any]) -> dict[str, str]: ...
```

## HOW

- Imports: `os`, `from importlib.metadata import PackageNotFoundError, version`,
  `from pathlib import Path`,
  `from ..mcp_workspace_git import extract_issue_number_from_branch, get_repository_identifier`.
- Never `from mcp_coder import __version__` (package `__init__` imports `llm` first; tach cycle).
- In `mlflow_conversation`, replace `tags={"provider": provider}` with a dict built as below.
  `start_run` already ignores tags when resuming; skip the computation then too.

## ALGORITHM

```
_mcp_coder_version: try version("mcp-coder") except PackageNotFoundError: "0.0.0.dev0+unknown"
_run_tags(md):
    branch, workdir = md.get("branch_name"), md.get("working_directory")
    repo = get_repository_identifier(Path(workdir)) if workdir else None
    issue = extract_issue_number_from_branch(branch) if branch else None
    tags = {workflow: md.get("workflow"), repo: repo.full_name if repo else None,
            issue_number: str(issue) if issue is not None else None, branch_name: branch,
            mcp_coder_version: _mcp_coder_version()} | {tag: os.environ.get(var) for _CI_ENV_TAGS}
    return {k: str(v) for k, v in tags.items() if v}
mlflow_conversation: tags = {"provider": provider}
    if not is_resuming: try: tags.update(_run_tags(metadata)) except Exception: logger.warning(..., exc_info=True)
```

`_run_tags` runs after the workflow `setdefault` from step 2, and only when MLflow is enabled
(it sits after the existing `_is_enabled()` early return).

## DATA

Tags on a new run, e.g. on Jenkins:
`{"provider": "claude", "workflow": "implement", "repo": "owner/repo", "issue_number": "1649",
"branch_name": "1649-…", "mcp_coder_version": "x.y.z", "ci.job_name": "...",
"ci.build_number": "2935", "ci.build_url": "https://…/2935/", "ci.executor": "3"}`.
Locally: no `ci.*` keys. No `step_name` run tag.

## Tests (write first) — `tests/llm/test_mlflow_run_tags.py`

Every test: `monkeypatch.delenv(var, raising=False)` for `JOB_NAME`, `BUILD_NUMBER`, `BUILD_URL`,
`WORKSPACE`, `EXECUTOR_NUMBER` (or `setenv` where the test needs them). Use the
`github_remote_repo` fixture (origin `https://github.com/owner/repo.git`) for `repo`.

- `_run_tags`: full metadata in `github_remote_repo` → `repo == "owner/repo"`,
  `issue_number == "1649"` for branch `1649-x`, `branch_name`, `workflow`, `mcp_coder_version`
  present; no `ci.*` keys.
- with the four Jenkins env vars set → all four `ci.*` tags with their values.
- branch without a number / no working_directory / no origin → those tags absent (no `None` values).
- `_mcp_coder_version` falls back when `version` raises `PackageNotFoundError` (patch it).
- `mlflow_conversation` with a mocked logger (`has_session` False): `start_run` gets
  `tags` containing `provider` and the `_run_tags` result.
- resuming (`has_session` True): `_run_tags` not called (patch it and assert), tags only `provider`.
- `_run_tags` raising → the call still completes, `start_run` called with `{"provider": ...}`.

## Existing tests — same hygiene

Existing tests that enter `mlflow_conversation` with an enabled mocked logger
(`tests/llm/test_interface_mlflow.py`, `tests/llm/test_mlflow_conversation_logger.py`) now reach
`_run_tags` on every new run. They must make no real git calls and get no `ci.*` tags under
Jenkins: add a module-level autouse fixture in each of these two files that patches
`mcp_coder.llm.mlflow_conversation_logger._run_tags` to return `{}`. (Tests in
`test_mlflow_run_tags.py` exercise the real `_run_tags` with the env vars cleared/set and the
`github_remote_repo` fixture or a stubbed `get_repository_identifier`.)
