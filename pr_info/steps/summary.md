# Summary — #1658 JenkinsClient: get one build, list and download its artifacts

## Goal

`JenkinsClient` gains a public API for one build and its archived artifacts, so
`tools/workflow_timing/` stops reaching into python-jenkins internals
(`client._client.get_build_info`, `client._client._session.get`).

## Architectural / design changes

- **Three new public `JenkinsClient` methods** (`src/mcp_coder/jenkins_operations/client.py`):
  - `get_build(job_path, build_number) -> BuildInfo`
  - `get_build_artifacts(job_path, build_number) -> list[str]` (relative paths)
  - `download_artifact(job_path, build_number, relative_path) -> bytes`
  
  All three handle errors as the existing methods do. A `JenkinsException` becomes
  `raise self._wrap_jenkins_error(...) from None`, which drops the raw HTML page from the
  traceback. Any other exception becomes `raise JenkinsError(f"{context}: {e}") from e`.
  None of them has `@log_function_call`: on `download_artifact` it would log the whole
  payload, and on the other two it would log an ERROR traceback per build.
- **No python-jenkins convenience helpers.** `get_build_info` hides 404s and
  `get_build_artifact_as_bytes` returns raw undecoded bytes. Instead, JSON comes from
  `self._client.get_info(item, query)` through `_get_json`, and bytes come from
  `self._client.jenkins_request(Request("GET", url)).content`.
- **URL encoding** is the same as in the sibling methods. The `get_info` item is
  passed unencoded (`job/A/job/mb/job/feature%2Fx/7`) because `get_info` quotes it
  itself. The download URL is `base_url + job_url_path(job_path)`, which encodes again
  (`feature%252Fx`), plus `/<n>/artifact/<quote(relative_path)>`.
- **Error diagnosis gets one more case.** `_wrap_jenkins_error` takes an optional
  `relative_path`. A 404 with job, build number and relative path set goes to the new
  `diagnostics.diagnose_artifact_404`. That function probes the build:
  - the build answers → the artifact is missing (wrong path or artifact retention);
  - the build is denied → `diagnose_build_404`;
  - anything else → "could not be determined".
  
  `_get_json` also takes `build_number`, so build lookups get the build-404 diagnosis.
- **Pure parsing reused.** `builds.parse_build(build, job_path)` turns one raw build dict
  into `BuildInfo`. `flatten_builds` now calls it, and `get_build` uses it with the new
  `builds.BUILD_QUERY`.
- **Tools.** `_sources.artifact_text(client, job, n, path)` decodes
  `download_artifact` as UTF-8 with `errors="replace"`. `jenkins_handle` and
  `build_artifacts` are removed. `build_timeline.py` and `logging_coverage.py` use the
  public client API. One visible change: `build_timeline` prints the status lowercase
  (`BuildInfo.status`).
- **No change to:** console timestamps, `tools/jenkins_download_log(s)`,
  `.large-files-allowlist`. `client.py` stays ≤ 750 lines and no code moves out of it.

## Files

| Action | Path |
|--------|------|
| modify | `src/mcp_coder/jenkins_operations/builds.py` — `BUILD_QUERY`, `parse_build`; `flatten_builds` uses it |
| modify | `src/mcp_coder/jenkins_operations/diagnostics.py` — `diagnose_artifact_404` |
| modify | `src/mcp_coder/jenkins_operations/client.py` — `_wrap_jenkins_error(relative_path)`, `_get_json(build_number)`, `get_build`, `get_build_artifacts`, `download_artifact` |
| modify | `tools/workflow_timing/_sources.py` — remove `jenkins_handle`, `build_artifacts`; new `artifact_text` signature; docstring |
| modify | `tools/workflow_timing/build_timeline.py` — use `get_build`, `get_build_artifacts`, `artifact_text` |
| modify | `tools/workflow_timing/logging_coverage.py` — use `client.get_build_artifacts` |
| modify | `tests/jenkins_operations/test_builds.py` — `parse_build` tests |
| modify | `tests/jenkins_operations/test_diagnostics.py` — `diagnose_artifact_404` tests |
| create | `tests/jenkins_operations/test_client_artifacts.py` — client method tests |
| modify | `tests/tools/workflow_timing/test_build_timeline.py` — `artifact_text` fake-client test |

## Steps

1. `builds.parse_build` + `BUILD_QUERY` (pure) — [step_1.md](./step_1.md)
2. `diagnostics.diagnose_artifact_404` (pure, probe-based) — [step_2.md](./step_2.md)
3. `JenkinsClient.get_build` / `get_build_artifacts` / `download_artifact` — [step_3.md](./step_3.md)
4. `tools/workflow_timing/` uses the public API — [step_4.md](./step_4.md)

## Pytest unit filter (used in every step)

```python
UNIT = ["not git_integration and not claude_cli_integration and not copilot_cli_integration and not install_integration and not jenkins_integration and not langchain_integration and not llm_integration and not mlflow_integration and not setup_integration and not textual_integration and not hub_probe_integration and not hub_ui_integration and not integration"]
```
