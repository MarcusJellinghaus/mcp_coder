# Step 4 — `tools/workflow_timing/` uses the public client API

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_4.md`)
> only. Step 3 is done (`JenkinsClient.get_build`, `get_build_artifacts` and
> `download_artifact` exist). TDD: write the `artifact_text` test first, then the
> code. Run mypy, ruff and the targeted pytest (unit filter from the summary) until
> they pass. Then run the full unit suite once, format the code, and make one commit.

## Precondition

If `JenkinsClient` in `src/mcp_coder/jenkins_operations/client.py` has no
`download_artifact` or no `get_build_artifacts`, write one line to
`pr_info/.blocked.txt` and stop.

## WHERE

- `tools/workflow_timing/_sources.py`
- `tools/workflow_timing/build_timeline.py`
- `tools/workflow_timing/logging_coverage.py`
- `tests/tools/workflow_timing/test_sources.py` (new)

## WHAT

```python
# _sources.py — replaces jenkins_handle, build_artifacts and the old artifact_text
def artifact_text(client: JenkinsClient, job: str, number: int, path: str) -> str:
    """Download one archived artifact as text (UTF-8, undecodable bytes replaced)."""
```

## HOW

- `_sources.py`:
  - Delete `jenkins_handle` and `build_artifacts`.
  - `artifact_text` returns
    `client.download_artifact(job, number, path).decode("utf-8", errors="replace")`.
  - Rewrite the module docstring's Jenkins bullet: it now uses the public
    `JenkinsClient` artifact API (`get_build_artifacts`, `download_artifact`) and no
    longer mentions `client._client`.
  - Drop `Any` from the imports only if it is no longer used.
- `build_timeline.py`:
  - Remove `jenkins_handle` from the `_sources` import.
  - Replace the `get_build_info` block (see ALGORITHM).
  - Call `artifact_text(client, job, args.build, path)`.
  - Update the module docstring line "1. Jenkins: ..." only if it names the private
    handle; it doesn't today, so it probably needs no change.
- `logging_coverage.py`:
  - Import only `mlflow_steps` from `_sources`.
  - In `artifact_coverage`: `paths = client.get_build_artifacts(job_path, int(build["build"]))`.
- No `._client` / `._session` access and no `protected-access` disable remains in
  `tools/workflow_timing/`. Confirm with `search_files(pattern=r"\._client|\._session|protected-access", glob="tools/workflow_timing/**")`.

## ALGORITHM (`build_timeline.main`, Jenkins part)

```
build = client.get_build(job, args.build)
phases = phase_spans(client.get_console_output(job, args.build))
start = build.timestamp.timestamp()
end = start + build.duration_ms / 1000 if build.duration_ms else datetime.now().timestamp()
paths = client.get_build_artifacts(job, args.build)
print(f"{build.display_name}  {build.status}")   # status is lowercase now
```

## DATA

- `artifact_text` → `str`; invalid UTF-8 becomes U+FFFD.
- `build_timeline` output is unchanged except that the status prints lowercase
  (`success`, `running`, ...).

## Tests (`test_sources.py`, new; mirrors `_sources.py`)

Import the module as `test_llm_timing.py` does:
`_sources = importlib.import_module("_sources")` (the folder's `conftest.py` puts
`tools/workflow_timing/` on `sys.path`).

- `artifact_text` with a fake client (a small class or `MagicMock`) whose
  `download_artifact` returns `b"ok \xff\n"`:
  - the result is `"ok �\n"`;
  - `download_artifact` was called once with `("A/Executor", 7, "repo/logs/x.log")`.

## Checks

- `run_mypy_check`, `run_ruff_check`,
  `run_pytest_check(markers=UNIT, extra_args=["tests/tools/workflow_timing/"])`.
- Then the full unit suite once: `run_pytest_check(markers=UNIT)`. The
  `tests/jenkins_operations/` and `tests/jenkins_tools/` tests must pass unchanged.
- `run_format_code`, then commit the three tool files and `test_sources.py`.

Manual verification against live Jenkins (`python tools/workflow_timing/build_timeline.py <build>`)
is done by the user after merge; it is not part of this step.
