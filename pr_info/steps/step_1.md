# Step 1 — Build links use the configured Jenkins server

Issue #1937, section 1. See `pr_info/steps/summary.md`.

## LLM prompt

> Read `pr_info/steps/summary.md` and this file, `pr_info/steps/step_1.md`. Implement step 1
> only: build `BuildInfo.url` from the configured Jenkins base URL instead of the URL
> Jenkins reports. Write the tests first, then the implementation. Keep the change
> minimal; `JobStatus.url` and `JenkinsClient.get_job_url` stay as they are. Finish with
> one commit containing tests and implementation, with all checks passing.

## WHERE

- `src/mcp_coder/jenkins_operations/builds.py` — `parse_build`, `flatten_builds`
- `src/mcp_coder/jenkins_operations/client.py` — `get_recent_builds`, `get_builds_overview`,
  `get_job_builds`, `get_build`
- Tests: `tests/jenkins_operations/test_builds.py`, `tests/jenkins_operations/test_client_builds.py`

## WHAT

```python
# builds.py
def parse_build(build: dict[str, Any], job_path: str, base_url: str) -> BuildInfo: ...
def flatten_builds(tree: dict[str, Any], base_url: str) -> list[BuildInfo]: ...
```

`base_url` is the server URL without a trailing slash (`JenkinsClientBase.base_url`).

## HOW

- `builds.py` imports `job_url_path` from `.diagnostics` (it already handles folders and
  encoded branch names; never build job URLs by hand).
- `flatten_builds` passes `base_url` to `parse_build` and to its recursive calls.
- `client.py`:
  - `get_recent_builds`: `flatten_builds(tree, self.base_url)`
  - `get_builds_overview` / `get_job_builds`: pass
    `lambda tree: flatten_builds(tree, self.base_url)` to `_get_json` instead of `flatten_builds`
  - `get_build`: `lambda build: parse_build(build, job_path, self.base_url)`
- Docstrings of `parse_build` / `BuildInfo` users: the url is built from the configured
  server, because Jenkins builds its own `url` from its "Jenkins URL" setting, which can be
  `localhost`.

## ALGORITHM

```
url = f"{base_url}{job_url_path(job_path)}/{build['number']}/"
BuildInfo(..., url=url, ...)   # build["url"] is no longer read
```

## DATA

`BuildInfo.url`: e.g. `"http://jenkins:8080/job/A/job/Executor/7/"`, always with a trailing `/`.

## TESTS

- `test_builds.py`: update every `parse_build(...)` / `flatten_builds(...)` call with a base
  URL; assert the url is built from it:
  - nested job `A/B/job` → `<base>/job/A/job/B/job/job/5/`
  - a raw build whose `url` names `http://localhost:8080/...` still yields the configured base
  - an encoded branch segment (`proj/feature%2Fx`) is encoded as `job_url_path` does
- `test_client_builds.py`: for `get_recent_builds`, `get_builds_overview`, `get_job_builds`
  and `get_build`, the mocked Jenkins reports `http://localhost:8080/...` urls while the
  client is built with `BASE_URL`; every returned `BuildInfo.url` starts with `BASE_URL`
  and ends with `/<number>/`.
- Slow / integration tests: `jenkins_integration` exercises this code against a real
  Jenkins; not required for this step.
