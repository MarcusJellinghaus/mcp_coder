# Step 2 — `diagnostics.diagnose_artifact_404`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_2.md`)
> only. TDD: write the tests first, then the code. Run mypy, ruff and the targeted
> pytest (unit filter from the summary) until they pass. Then run the full unit suite
> once, format the code, and make one commit.

## WHERE

- `src/mcp_coder/jenkins_operations/diagnostics.py` (place it after `diagnose_build_404`)
- `tests/jenkins_operations/test_diagnostics.py`

## WHAT

```python
def diagnose_artifact_404(
    session: Session,
    base_url: str,
    job_path: str,
    build_number: int,
    relative_path: str,
) -> str:
    """Diagnose a 404 raised while downloading a build artifact."""
```

## HOW

- Reuse `probe`, `job_url_path`, `_probe_outcome`, `_DENIED_STATUSES`,
  `diagnose_build_404` and `DOCS_POINTER`. No new imports.
- In the docstring, explain why the build is probed first: the build answering
  rules out a permission problem.

## ALGORITHM

```
result = probe(session, base_url, job_url_path(job_path) + f"/{build_number}/api/json")
if result.status == 200:
    return f"404 - artifact '{relative_path}' of '{job_path}' #{build_number} was not found, "
           "but the build is readable: the path is wrong or the artifact was discarded "
           "by artifact retention (not a permission problem)"
if result.status in _DENIED_STATUSES:
    return diagnose_build_404(session, base_url, job_path, build_number)
return f"404 on artifact '{relative_path}' of '{job_path}' #{build_number} - whether the "
       f"build is readable could not be determined: the probe of build #{build_number} "
       f"{_probe_outcome(result)}. Check the server itself before changing any permissions. {DOCS_POINTER}"
```

## DATA

- Returns one complete diagnosis string for the operator. The 200 case has no
  `DOCS_POINTER` and no permission advice, like the "readable job" message of
  `diagnose_build_404`.

## Tests (`TestDiagnoseArtifact404`, reuse `_session` / `_response`)

Build probe URL: `f"{BASE_URL}/job/Windows-Agents/job/Executor/42/api/json"`.

- Build probe 200 → the message names the artifact path and `#42`, says "artifact
  retention", and contains neither `"Job/Read"` nor `DOCS_POINTER`.
- Build probe 404 with the job probe 200 → delegates to `diagnose_build_404`: the
  message contains `"build #42"` and `"log rotation"`.
- Build probe raises `RequestException("connection refused")` → the message contains
  `"could not be determined"`, `"did not complete"` and `"connection refused"`, and
  does not contain `"Job/Read"`.

## Checks

`run_mypy_check`, `run_ruff_check`,
`run_pytest_check(markers=UNIT, extra_args=["tests/jenkins_operations/test_diagnostics.py"])`,
then the full unit suite once: `run_pytest_check(markers=UNIT)`, then
`run_format_code`, then commit `diagnostics.py` and `test_diagnostics.py`.
