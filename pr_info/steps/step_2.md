# Step 2 — `JenkinsClient.get_console_progress`

## LLM prompt

Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md` only. Write the tests first, then the code. One commit: tests and implementation of this step.

## WHERE

- `src/mcp_coder/jenkins_operations/client.py`
- New test file `tests/jenkins_operations/test_client_progress.py` (mock style of `tests/jenkins_operations/test_client_artifacts.py`: `@patch(_JENKINS)`, `_mock_jenkins` from `.conftest`)

## WHAT

```python
# No @log_function_call: it would log the console text; the hub calls it every few minutes.
def get_console_progress(
    self, job_path: str, build_number: int, start: int
) -> tuple[str, int, bool]:
    """Fetch a build's console text from byte offset ``start`` (logText/progressiveText).

    Returns:
        (text, size, more): the text after ``start``; ``X-Text-Size``, the
        byte offset after that text (next ``start``); ``X-More-Data`` is true
        (the build is still writing).

    Raises:
        JenkinsError: For any Jenkins or transport failure, or a malformed size.
    """
```

## HOW

- Same structure as `download_artifact`: URL built with `self.base_url` and `job_url_path(job_path)`; `self._client.jenkins_request(Request("GET", url))`; `JenkinsException` → `self._wrap_jenkins_error(e, context, job_path=job_path, build_number=build_number) from None`; any other exception → `JenkinsError(f"{context}: {e}") from e`.
- Context: `f"Failed to read console progress of '{job_path}' #{build_number}"`.
- Parse the headers inside the `try`, so a malformed `X-Text-Size` becomes a `JenkinsError`.

## ALGORITHM

```
url = f"{base_url}{job_url_path(job_path)}/{build_number}/logText/progressiveText?start={start}"
response = jenkins_request(GET url)
body = bytes(response.content)
size = int(response.headers.get("X-Text-Size", start + len(body)))
more = response.headers.get("X-More-Data", "").lower() == "true"
return body.decode("utf-8", errors="replace"), size, more
```

## DATA

`(text: str, size: int, more: bool)`; `size` is in bytes and only ever compared with another `size`.

## Tests

- URL: encoded job segments (`feature%252Fx` as in the artifact test) and `?start=123`.
- Headers parsed: `X-Text-Size: 456`, `X-More-Data: true` → `(text, 456, True)`; without `X-More-Data` → `more` False; without `X-Text-Size` → `start + len(content)`.
- Invalid UTF-8 bytes decode with replacement characters.
- `NotFoundException` / `JenkinsException` → `JenkinsError` with the context text, `__cause__ is None`; malformed size → `JenkinsError`.
