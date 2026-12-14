# Step 1 — `JenkinsTimeoutError`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_1.md`) only.
> Write the tests first, then the code. Keep the change minimal; one commit for this step.

## WHERE

- `src/mcp_coder/jenkins_operations/client_base.py`
- `tests/jenkins_operations/test_client_builds.py` (class `TestGetRecentBuilds`)

## WHAT

```python
class JenkinsTimeoutError(JenkinsError):
    """A Jenkins request timed out (python-jenkins ``TimeoutException``)."""
```

`JenkinsClientBase._wrap_jenkins_error(...) -> JenkinsError` — signature unchanged; returns a
`JenkinsTimeoutError` instead of a plain `JenkinsError` when `exc` is a `TimeoutException`.

## HOW

- Import `TimeoutException` from `jenkins` next to the existing `Jenkins, JenkinsException,
  NotFoundException` import in `client_base.py` (`jenkins_operations` may import `jenkins`).
- Define `JenkinsTimeoutError` directly below `JenkinsError`.
- Do not export it from `jenkins_operations/__init__.py`; callers import it from `client_base`.
- Every client method already routes `JenkinsException` through `_wrap_jenkins_error` (and raises
  it `from None`), so this one place covers `_get_json` and all other methods.

## ALGORITHM

```
detail = <existing diagnosis, unchanged>
error_type = JenkinsTimeoutError if isinstance(exc, TimeoutException) else JenkinsError
return error_type(f"{context}: {detail}")
```

## DATA

Same message text as today; only the exception class differs. `JenkinsTimeoutError` is a
`JenkinsError`, so existing `except JenkinsError` handlers keep working.

## Tests (write first)

In `tests/jenkins_operations/test_client_builds.py`, `TestGetRecentBuilds`:

- Extend `test_timeout_goes_through_wrap`: additionally assert
  `type(excinfo.value) is JenkinsTimeoutError` (keep the `match="timed out"` and
  `__cause__ is None` assertions).
- Add `test_other_jenkins_exception_is_not_a_timeout`: `get_info` raises
  `JenkinsException("Error in request: boom")` → `type(excinfo.value) is JenkinsError`.
