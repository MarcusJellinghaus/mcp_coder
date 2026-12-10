# Step 3 — `JenkinsClient.get_build`, `get_build_artifacts`, `download_artifact`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_3.md`)
> only. Steps 1 and 2 are done (`builds.parse_build`, `builds.BUILD_QUERY` and
> `diagnostics.diagnose_artifact_404` exist). TDD: write the tests first, then the
> code. Run mypy, ruff and the targeted pytest (unit filter from the summary) until
> they pass. Then run the full unit suite once, format the code, and make one commit.

## Precondition

If `parse_build`, `BUILD_QUERY` (in `builds.py`) or `diagnose_artifact_404` (in
`diagnostics.py`) is missing, write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- `src/mcp_coder/jenkins_operations/client.py`
- `tests/jenkins_operations/test_client_artifacts.py` (new)

## WHAT

```python
# changed signatures (new trailing keyword parameters default to None)
def _wrap_jenkins_error(self, exc, context, job_path=None, build_number=None,
                        relative_path: str | None = None) -> JenkinsError
def _get_json(self, item, query, context, parse, job_path=None,
              build_number: int | None = None) -> _T

# new public methods (no @log_function_call; add a one-line comment saying why)
def get_build(self, job_path: str, build_number: int) -> BuildInfo
def get_build_artifacts(self, job_path: str, build_number: int) -> list[str]
def download_artifact(self, job_path: str, build_number: int, relative_path: str) -> bytes
```

## HOW

- Imports: add `BUILD_QUERY` and `parse_build` from `.builds`, `diagnose_artifact_404`
  from `.diagnostics`, and `from urllib.parse import quote`.
- `_wrap_jenkins_error`, in the `NotFoundException` branch: add a first case
  `if job_path and build_number is not None and relative_path is not None:` that calls
  `diagnose_artifact_404(self.probe_session, self.base_url, job_path, build_number, relative_path)`.
  Leave the existing cases unchanged. Document `relative_path` in Args.
- `_get_json`: pass `build_number=build_number` through to `_wrap_jenkins_error`.
- Item for `get_info`, unencoded as in the sibling methods:
  `"/".join(f"job/{p}" for p in job_path.split("/") if p) + f"/{build_number}"`.
- `get_build`: `self._get_json(item, BUILD_QUERY, context, lambda b: parse_build(b, job_path), job_path, build_number)`.
- `get_build_artifacts`: `self._get_json(item, "?tree=artifacts[relativePath]", context,
  lambda info: [str(a["relativePath"]) for a in info.get("artifacts") or []], job_path, build_number)`.
- `download_artifact`: its own `try`, like `get_console_output`. A `JenkinsException`
  becomes `raise self._wrap_jenkins_error(e, context, job_path=..., build_number=..., relative_path=...) from None`.
  Any other `Exception` becomes `raise JenkinsError(f"{context}: {e}") from e`.

## ALGORITHM (`download_artifact`)

```
url = f"{self.base_url}{job_url_path(job_path)}/{build_number}/artifact/{quote(relative_path)}"
context = f"Failed to download artifact '{relative_path}' of '{job_path}' #{build_number}"
try: response = self._client.jenkins_request(Request("GET", url))
except JenkinsException → wrap (relative_path set) from None
except Exception → JenkinsError(context: e) from e
return bytes(response.content)
```

## DATA

- Contexts:
  - `get_build`: `Failed to get build '<job>' #<n>`
  - `get_build_artifacts`: `Failed to list artifacts of '<job>' #<n>`
  - `download_artifact`: `Failed to download artifact '<path>' of '<job>' #<n>`
- `get_build` → `BuildInfo` with `label=None`.
- `get_build_artifacts` → relative paths in Jenkins order; `[]` when there are none.
- `download_artifact` → `bytes`. Wrap in `bytes(...)` because `self._client` is
  untyped and `mypy --strict` rejects returning `Any`.

## Tests (`test_client_artifacts.py`)

Patch `mcp_coder.jenkins_operations.client.Jenkins`. Use `_mock_jenkins`,
`_response`, `BASE_URL`, `FIXTURE_HTML` and `FORBIDDEN_HEAD` from `.conftest`.
Job `"A/mb/feature%2Fx"`, build 7.

- `get_build`: `get_info` is called with `item="job/A/job/mb/job/feature%2Fx/7"` and
  `query=BUILD_QUERY`. It returns a `BuildInfo` with the right number, lowercase
  status and `job_path`.
- `get_build_artifacts`: same item, `query="?tree=artifacts[relativePath]"`. It returns
  the relative paths, and `[]` when the response has no `artifacts` key.
- `download_artifact`: `jenkins_request` gets a `Request` with method `GET` and URL
  `f"{BASE_URL}/job/A/job/mb/job/feature%252Fx/7/artifact/repo/logs/a%20b.log"`
  (for the path `"repo/logs/a b.log"`). It returns `response.content` as `bytes`.
- 404 where the build is missing: `get_build` on job `"A/B"` with `get_info` raising
  `NotFoundException`, and probe `f"{BASE_URL}/job/A/job/B/api/json"` → 200. The
  message contains the context and `"build #7"`, and `__cause__ is None`.
- 404 where the artifact is missing: `download_artifact` on `"A/B"` with
  `jenkins_request` raising `NotFoundException`, and probe
  `f"{BASE_URL}/job/A/job/B/7/api/json"` → 200. The message contains the artifact
  path and `"artifact retention"`, and `__cause__ is None`.
- 403: `download_artifact` with `jenkins_request` raising
  `JenkinsException(FORBIDDEN_HEAD + "\n" + FIXTURE_HTML)`, and probe
  `f"{BASE_URL}/api/json"` → 403. The message contains `"403 Forbidden on /api/json"`
  and no `"<html"`.
- One test parametrized over the three methods × {`TimeoutException`,
  `requests.ConnectionError`}. The side effect goes on `get_info` for the two JSON
  methods and on `jenkins_request` for `download_artifact`. Expect a `JenkinsError`
  whose message starts with the method's context. `__cause__ is None` for the
  timeout; for `ConnectionError`, `__cause__` is the original error.

## Checks

`run_mypy_check`, `run_ruff_check`,
`run_pytest_check(markers=UNIT, extra_args=["tests/jenkins_operations/"])` (the existing
client tests must pass unchanged), then the full unit suite once:
`run_pytest_check(markers=UNIT)`. It covers `tests/jenkins_tools/`, which must pass
unchanged after the `_wrap_jenkins_error` / `_get_json` changes. Then
`check_file_size(max_lines=750)`. If `client.py`
is over 750 lines, shorten the docstrings of the new methods; do not move code out and
do not touch `.large-files-allowlist`. Then `run_format_code` and commit `client.py`
and `test_client_artifacts.py`.
