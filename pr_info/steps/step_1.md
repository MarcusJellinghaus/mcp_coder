# Step 1: Move the python-jenkins message helpers to `diagnostics.py`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md` exactly.
>
> This is a pure move (rules: `.claude/knowledge_base/refactoring_principles.md`). Move `_AUTH_FAIL_RE`, `_clean_jenkins_message` and `_http_error_hint` from `src/mcp_coder/jenkins_operations/client.py` to `diagnostics.py`, and rename them to public names. Move the test class `TestHttpErrorHint` from `tests/jenkins_operations/test_client_errors.py` to `test_diagnostics.py` by hand.
>
> Change nothing inside the moved code except the renamed names. Use only the MCP tools. Run the step's checks, run `mcp__mcp-tools-py__run_format_code`, and make exactly one commit.

## WHERE

- `src/mcp_coder/jenkins_operations/client.py`: loses the three helpers and imports them from `.diagnostics`.
- `src/mcp_coder/jenkins_operations/diagnostics.py`: gains them, appended at the end of the file where `move_symbol` puts them.
- `tests/jenkins_operations/test_client_errors.py`: loses `TestHttpErrorHint` and the `_http_error_hint` import.
- `tests/jenkins_operations/test_diagnostics.py`: gains `TestHttpErrorHint` at the end of the file, and imports `http_error_hint`.

## WHAT (signatures after the move, bodies unchanged)

```python
# diagnostics.py
AUTH_FAIL_RE: re.Pattern[str]          # was client._AUTH_FAIL_RE
def clean_jenkins_message(text: str) -> str: ...   # was client._clean_jenkins_message
def http_error_hint(status_code: int) -> str: ...  # was client._http_error_hint
```

## HOW

1. Run `mcp__mcp-tools-py__move_symbol(source_file="src/mcp_coder/jenkins_operations/client.py", symbol_names=["_AUTH_FAIL_RE", "_clean_jenkins_message", "_http_error_hint"], dest_file="src/mcp_coder/jenkins_operations/diagnostics.py", dry_run=True)`. Review the preview, then run it for real.
   - If the tool errors, move the three whole top-level statements by hand instead.
2. Fix up the move:
   - **Comment block:** the 3-line comment directly above `_AUTH_FAIL_RE` ("The literal message python-jenkins builds …") must sit above it in `diagnostics.py`, not in `client.py`. Move it by hand if needed.
   - **diagnostics.py imports:** it must not import anything from `client`. It already has `import re` and defines `extract_jenkins_error`, so no new imports are needed.
   - **client.py imports:** call sites must use plain names, not `diagnostics.X`. Add the three names to the existing `from .diagnostics import (...)` block (relative import).
   - **client.py keeps:** `import re` (used by `get_recent_builds` for `re.Pattern`).
3. Run `mcp__mcp-tools-py__rename_symbol` on `src/mcp_coder/jenkins_operations/diagnostics.py` three times:
   - `_AUTH_FAIL_RE` → `AUTH_FAIL_RE`
   - `_clean_jenkins_message` → `clean_jenkins_message`
   - `_http_error_hint` → `http_error_hint`
4. Tests, by hand:
   - `move_symbol` may have rewritten call sites in `test_client_errors.py` to module-qualified names (e.g. `diagnostics._http_error_hint(409)`). Inside `TestHttpErrorHint`, change them back to the plain imported name (`http_error_hint(...)`), and check that the import headers of both test files import exactly the names used.
   - Cut the whole `class TestHttpErrorHint` from `test_client_errors.py` and append it to the end of `test_diagnostics.py`.
   - Add `http_error_hint` to `test_diagnostics.py`'s `from mcp_coder.jenkins_operations.diagnostics import (...)`.
   - In `test_client_errors.py`, the client import becomes `from mcp_coder.jenkins_operations.client import JenkinsClient, JenkinsError`.
   - Update the class docstring "Tests for _http_error_hint helper." to "Tests for http_error_hint helper." (stale name only).
5. Search for leftovers, one call per directory so the plan files under `pr_info/` cannot match: `mcp__mcp-workspace__search_files(pattern="_AUTH_FAIL_RE|_clean_jenkins_message|_http_error_hint", glob="src/**/*.py")` and the same with `glob="tests/**/*.py"`. Both must return no matches.

## ALGORITHM

None: moved code is unchanged. After the step, call sites in `client.py` read:

```python
elif (match := AUTH_FAIL_RE.search(str(exc))) and match.group(1) in ("401", "403"):
    ...
detail = clean_jenkins_message(str(exc))
hint = http_error_hint(code)
```

## DATA

No new data structures. Return values are unchanged: `clean_jenkins_message` returns a single-line `str`, and `http_error_hint` returns a hint `str` or `""`.

## Checks (all must pass before the commit)

- `mcp__mcp-tools-py__run_pytest_check` with the unit-filter `markers` from CLAUDE.md and `extra_args=["tests/jenkins_operations/test_diagnostics.py", "tests/jenkins_operations/test_client_errors.py", "tests/jenkins_operations/test_client.py"]`
  - `TestHttpErrorHint` must report 2 passed tests (add `"-k", "TestHttpErrorHint"` in a second run to confirm).
- `mcp__mcp-tools-py__run_mypy_check`
- `mcp__mcp-tools-py__run_ruff_check`
- `mcp__mcp-tools-py__run_format_code`, then commit only the four files above with `mcp__mcp-workspace__git_commit(paths=[...])`.

If a check cannot pass without editing moved code beyond the allowed edits, write one line to `pr_info/.blocked.txt` and stop.

## Commit message

```
refactor(jenkins): move python-jenkins message helpers to diagnostics.py
```
