# Step 2 — `JenkinsClient.get_job_builds`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_2.md`) only.
> Step 1 (`JenkinsTimeoutError`) is done. Write the tests first, then the code. Do not change
> `get_builds_overview`, `get_recent_builds` or `build_tree_query`. One commit for this step.

## WHERE

- `src/mcp_coder/jenkins_operations/builds.py` — one public constant
- `src/mcp_coder/jenkins_operations/client.py` — new method on `JenkinsClient`
- `tests/jenkins_operations/test_client_overview.py` — new class `TestGetJobBuilds`; update the
  module docstring to name both methods

## WHAT

```python
# builds.py, next to _BUILD_FIELDS / _PARAMETERS
PARAMETER_BUILD_FIELDS = _BUILD_FIELDS + _PARAMETERS

# client.py
# No @log_function_call: the caller logs (same as get_builds_overview).
def get_job_builds(self, job_path: str, start: int, end: int) -> list[BuildInfo]:
    """List one job's builds ``start`` to ``end - 1``, newest first, with parameters.

    Always uses ``allBuilds`` (``builds`` never pages past 100). A range past the end
    returns fewer builds or ``[]``.

    Raises:
        JenkinsError: For any Jenkins or transport failure; JenkinsTimeoutError on a timeout.
    """  # noqa: DOC502 - raised by _get_json, part of this contract
```

## HOW

- Import `PARAMETER_BUILD_FIELDS` in `client.py` from `.builds` (existing import block).
- Reuse `_info_item(job_path)`, `flatten_builds` and `self._get_json` — no new parsing.
- No argument validation (the only caller passes constants).

## ALGORITHM

```
query = f"?tree=fullName,allBuilds[{PARAMETER_BUILD_FIELDS}]{{{start},{end}}}"
context = f"Failed to list builds {start}-{end} of '{job_path}'"
return self._get_json(_info_item(job_path), query, context, flatten_builds, job_path)
```

`fullName` is requested because `flatten_builds` reads it as the builds' `job_path`.

## DATA

`list[BuildInfo]` in Jenkins order (newest first), `label` set from the `LABEL` parameter.

## Tests (write first) — `TestGetJobBuilds`

Use the file's `_build` helper and a job dict with an `allBuilds` key instead of `builds`.

- `test_requests_all_builds_range_with_parameters`: `get_job_builds("A/Executor", 100, 1000)` →
  `get_info` called once with `item="job/A/job/Executor"` and the literal query
  `"?tree=fullName,allBuilds[number,building,result,timestamp,duration,url,displayName,actions[parameters[name,value]]]{100,1000}"`;
  result keeps Jenkins order and has `job_path == "A/Executor"` and `label == "label N"`.
- `test_empty_range_returns_empty_list`: `{"fullName": "A/Executor", "allBuilds": []}` → `[]`.
- `test_timeout_raises_jenkins_timeout_error`: `get_info` raises
  `TimeoutException("Error in request: timed out")` → `JenkinsTimeoutError`, message starts with
  `"Failed to list builds 100-1000 of 'A/Executor'"`.
