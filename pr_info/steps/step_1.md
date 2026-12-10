# Step 1 — `builds.parse_build` and `BUILD_QUERY`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_1.md`)
> only. TDD: write the tests first, then the code. Run mypy, ruff and the targeted
> pytest (unit filter from the summary) until they pass. Then run the full unit suite
> once, format the code, and make one commit.

## WHERE

- `src/mcp_coder/jenkins_operations/builds.py`
- `tests/jenkins_operations/test_builds.py`

## WHAT

```python
BUILD_QUERY = "?tree=" + _BUILD_FIELDS   # module constant, next to EXECUTORS_QUERY

def parse_build(build: dict[str, Any], job_path: str) -> BuildInfo:
    """Turn one raw Jenkins build dict into a BuildInfo."""
```

Place `BUILD_QUERY` after the `_BUILD_FIELDS` definition (it depends on it).

## HOW

- `parse_build` is the body of the inner loop of `flatten_builds`, moved out unchanged.
- `flatten_builds` keeps its signature and behaviour. Its loop becomes
  `result.extend(parse_build(b, job_path) for b in builds)`.
- No new imports.

## ALGORITHM

```
folder, job_name = split_job_path(job_path)
status = map_status(build)
duration_ms = None if status in ("running", "unknown") else build.get("duration")
timestamp = datetime.fromtimestamp(build["timestamp"] / 1000, tz=UTC)
label = parameter_value(build.get("actions"), "LABEL")   # None when no actions
return BuildInfo(job_path, folder, job_name, build["number"], status, timestamp,
                 duration_ms, build["url"], build.get("displayName") or "", label)
```

## DATA

- Returns `BuildInfo`. `label` is None when the dict has no `actions`, which is always
  the case with `BUILD_QUERY`.
- `BUILD_QUERY == "?tree=number,building,result,timestamp,duration,url,displayName"`.

## Tests (`test_builds.py`, reuse the existing `_build` helper)

- A finished build in a nested job (`"A/B/job"`) → folder `"A/B"`, job_name `"job"`,
  status lowercase, `duration_ms` set, UTC timestamp, `display_name` copied.
- A running build → status `"running"`, `duration_ms is None`.
- No `displayName` and no `actions` → `display_name == ""`, `label is None`.
- `actions` with a `LABEL` parameter → `label` set.
- `BUILD_QUERY` starts with `"?tree="` and contains `"displayName"`.
- The existing `flatten_builds` tests must pass unchanged.

## Checks

`run_mypy_check`, `run_ruff_check`,
`run_pytest_check(markers=UNIT, extra_args=["tests/jenkins_operations/test_builds.py"])`,
then the full unit suite once: `run_pytest_check(markers=UNIT)` (`flatten_builds` is
also used outside `builds.py`), then `run_format_code`, then commit `builds.py` and `test_builds.py`.
