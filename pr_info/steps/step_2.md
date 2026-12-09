# Step 2: Move the Jenkins credentials code to a new `credentials.py`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md` exactly.
>
> This is a pure move (rules: `.claude/knowledge_base/refactoring_principles.md`, plus the extra allowed edits listed in the summary).
> - **Source:** move `get_jenkins_config`, `_ENV_NAMES` (renamed `ENV_NAMES`), `JenkinsCredentialsError` and `get_jenkins_credentials` from `src/mcp_coder/jenkins_operations/client.py` to a new `credentials.py`. `create_jenkins_client` stays in `client.py`.
> - **Tests:** rename `test_client_credentials.py` to `test_credentials.py`, move the test classes and the `_config` helper by hand, and update the 21 patch targets.
>
> Use only the MCP tools. Run the step's checks and the final verification, run `mcp__mcp-tools-py__run_format_code`, and make exactly one commit.

## WHERE

Source:
- `src/mcp_coder/jenkins_operations/credentials.py` (new)
- `src/mcp_coder/jenkins_operations/client.py`
- `src/mcp_coder/jenkins_operations/__init__.py` (docstring only)
- `src/mcp_coder/cli/commands/verify_jenkins.py`, `src/mcp_coder/cli/commands/coordinator/commands.py`, `src/mcp_coder/workflows/coordinator/dry_run.py` (imports only, rewritten by `move_symbol`)

Tests:
- `tests/jenkins_operations/test_client_credentials.py` → renamed to `tests/jenkins_operations/test_credentials.py`
- `tests/jenkins_operations/test_client.py`
- `tests/jenkins_operations/test_client_errors.py` (docstring only)
- `tests/jenkins_operations/conftest.py`
- `tests/cli/commands/test_verify_jenkins.py`
- `tests/jenkins_tools/conftest.py`, `test_builds.py`, `test_download_log.py`, `test_download_logs.py`, `test_watch_cli.py`

## WHAT (signatures after the move, bodies unchanged)

```python
# credentials.py
def get_jenkins_config() -> dict[str, str | None]: ...
ENV_NAMES: dict[str, str]                 # was client._ENV_NAMES
class JenkinsCredentialsError(ValueError):
    def __init__(self, missing: list[str]) -> None: ...
def get_jenkins_credentials() -> tuple[str, str, str]: ...

# client.py (unchanged, stays)
def create_jenkins_client() -> "JenkinsClient": ...
```

`credentials.py` layout:

```python
"""Jenkins settings from environment variables or the config file.

Configuration:
    <the Configuration: block moved verbatim from client.py's module docstring>
"""

from ..utils.user_config import get_config_values

# get_jenkins_config, then the "# Setting key -> ..." comment + ENV_NAMES (with its
# "# nosec B105" comment), JenkinsCredentialsError, get_jenkins_credentials, in the
# original order
```

No `logger`: nothing in `credentials.py` logs.

## HOW

### A. Source

1. Run `mcp__mcp-tools-py__move_symbol(source_file="src/mcp_coder/jenkins_operations/client.py", symbol_names=["get_jenkins_config", "_ENV_NAMES", "JenkinsCredentialsError", "get_jenkins_credentials"], dest_file="src/mcp_coder/jenkins_operations/credentials.py", dry_run=True)`. Review the preview, then run it for real.
   - If the tool errors, move the four whole top-level statements by hand instead, and update the importers listed under WHERE by hand.
2. Run `mcp__mcp-tools-py__rename_symbol(file="src/mcp_coder/jenkins_operations/credentials.py", symbol_name="_ENV_NAMES", new_name="ENV_NAMES")`.
3. Fix up `credentials.py`:
   - **Docstring:** add the module docstring shown above.
   - **Imports:** a relative `get_config_values` import, and no import from `client` (no `logger`).
   - **Comments:** the comment `# Setting key -> the environment variable that overrides it.` sits directly above `ENV_NAMES` (move it by hand if needed). The `# nosec B105` comment on the `api_token` entry is kept.
4. Fix up `client.py`:
   - **Imports:** `from .credentials import ENV_NAMES, JenkinsCredentialsError, get_jenkins_credentials`, with plain-name call sites in `create_jenkins_client`.
   - **Removed imports:** `from ..utils.user_config import get_config_values` is gone, and no import of `get_jenkins_config` remains.
   - **Docstring:** the `Configuration:` block is removed from the module docstring; the rest stays.
   - **Kept:** `import re`.
5. Fix up the importers:
   - `verify_jenkins.py`, `coordinator/commands.py` and `dry_run.py` must use relative imports: `JenkinsClient` / `JenkinsError` from `...client`, `get_jenkins_credentials` from `...credentials`.
   - Undo any module-qualified call sites.
6. `__init__.py` docstring: "See client.py for configuration details." → "See credentials.py for configuration details."

### B. Tests (classes and helper moved by hand, whole statements only)

0. `move_symbol` in A.1 may have rewritten call sites in `test_client.py` and `test_client_credentials.py` to module-qualified names (e.g. `credentials.get_jenkins_config()`). Inside `TestGetJenkinsConfig`, `TestGetJenkinsCredentials` and `TestCreateJenkinsClient`, change them back to the plain imported names. After steps 1–6 below, check that each test file's import header imports exactly the names its classes use.

1. Run `mcp__mcp-workspace__move_file("tests/jenkins_operations/test_client_credentials.py", "tests/jenkins_operations/test_credentials.py")`.
2. Move `_config` from `test_credentials.py` to the end of `tests/jenkins_operations/conftest.py`, unchanged. Both test files import it with `from .conftest import _config`.
3. Move `class TestCreateJenkinsClient` from `test_credentials.py` to `test_client.py`, directly after the imports and constants.
   - Its `f"{_CLIENT}.get_jenkins_config"` patches become `f"{_CREDENTIALS}.get_jenkins_config"`.
   - Its `f"{_CLIENT}.JenkinsClient"` patches stay.
4. Move `class TestGetJenkinsConfig` from `test_client.py` to `test_credentials.py`, placed before `TestGetJenkinsCredentials`.
   - Its two `@patch("mcp_coder.jenkins_operations.client.get_config_values")` become `"mcp_coder.jenkins_operations.credentials.get_config_values"`.
   - `@patch("mcp_coder.utils.user_config.get_config_file_path")` stays.
5. `test_credentials.py` header:
   - **Docstring:** `"""Tests for get_jenkins_config, get_jenkins_credentials and JenkinsCredentialsError."""`
   - **Imports:** `from pathlib import Path`, `from unittest.mock import MagicMock, patch`, `import pytest`, `from mcp_coder.jenkins_operations.credentials import JenkinsCredentialsError, get_jenkins_config, get_jenkins_credentials`, `from .conftest import _config`.
   - **Constant:** `_CLIENT = ...` becomes `_CREDENTIALS = "mcp_coder.jenkins_operations.credentials"`, and every `f"{_CLIENT}.` there becomes `f"{_CREDENTIALS}.`. That is 1 `get_config_values` and 4 `get_jenkins_config` patches.
6. `test_client.py` header:
   - **Docstring:** "Covers config resolution, construction, …" → "Covers construction (including create_jenkins_client), …". The rest of the docstring stays.
   - **Dropped imports:** `from pathlib import Path` and `get_jenkins_config`.
   - **Added imports:** `create_jenkins_client` from `...client`, `JenkinsCredentialsError` from `mcp_coder.jenkins_operations.credentials`, `_config` added to the `.conftest` import.
   - **Constants:** `_CLIENT = "mcp_coder.jenkins_operations.client"` and `_CREDENTIALS = "mcp_coder.jenkins_operations.credentials"`.
7. `test_client_errors.py` docstring: "(which covers config, construction, the probe seam and the happy paths)" → "(which covers construction, the probe seam and the happy paths)".
8. `tests/cli/commands/test_verify_jenkins.py`:
   - `_CLIENT = "mcp_coder.jenkins_operations.client"` → `_CREDENTIALS = "mcp_coder.jenkins_operations.credentials"`. Its 2 uses (the `get_jenkins_config` patches) follow.
   - `_UNPATCHED` docstring: ``client.get_jenkins_config`` → ``credentials.get_jenkins_config``, and ``jenkins_operations.client`` → ``jenkins_operations.credentials``.
9. `tests/jenkins_tools/`: add `from mcp_coder.jenkins_operations import credentials as credentials_module`. In every `monkeypatch.setattr(client_module, "get_jenkins_config", ...)`, replace `client_module` with `credentials_module`. The sites:
   - `conftest.py` ×1
   - `test_builds.py` ×3
   - `test_download_log.py` ×2
   - `test_download_logs.py` ×2
   - `test_watch_cli.py` ×1

   `client_module` stays for the `JenkinsClient` patches.
10. Search for leftovers, one call per directory so the plan files under `pr_info/` cannot match: `mcp__mcp-workspace__search_files(pattern="client\\.get_jenkins_config|client\\.get_config_values|client_module,\\s*$|_ENV_NAMES|test_client_credentials", glob="src/**/*.py")` and the same with `glob="tests/**/*.py"`. Neither may return a match that still patches these names in `client`. Check each `client_module,` hit is followed by `"JenkinsClient"`.

## ALGORITHM

None: moved code is unchanged. Resulting call chain (unchanged behaviour):

```
create_jenkins_client()             # client.py
  -> get_jenkins_credentials()      # credentials.py
       -> get_jenkins_config()      # credentials.py, patched at credentials.get_jenkins_config
            -> get_config_values()  # utils.user_config, patched at credentials.get_config_values
  -> JenkinsClient(...)             # client.py, patched at client.JenkinsClient
```

## DATA

Unchanged:
- `get_jenkins_config()` returns a `{"server_url", "username", "api_token"}` dict with `str | None` values.
- `get_jenkins_credentials()` returns a `(server_url, username, api_token)` tuple.
- `ENV_NAMES` maps setting key → environment-variable name.

## Checks (all must pass before the commit)

1. **Targeted tests:** `mcp__mcp-tools-py__run_pytest_check` with the unit-filter `markers` from CLAUDE.md and `extra_args=["tests/jenkins_operations", "tests/jenkins_tools", "tests/cli/commands/test_verify_jenkins.py", "tests/cli/commands/coordinator"]`.
2. **Test count:** run the same check with `extra_args=["tests/jenkins_operations/test_credentials.py", "tests/jenkins_operations/test_client.py", "tests/jenkins_operations/test_diagnostics.py", "-k", "TestGetJenkinsConfig or TestGetJenkinsCredentials or TestCreateJenkinsClient or TestHttpErrorHint"]`. It must report exactly **18** passed tests.
3. **Static and architecture checks:** `run_mypy_check`, `run_ruff_check`, `run_pylint_check`, `run_vulture_check`, `run_lint_imports_check`, `run_tach_check`.
4. **Full unit suite:** `run_pytest_check` with the unit-filter `markers`, once.
5. **File size:** `mcp__mcp-workspace__check_file_size(max_lines=650)`. None of the 8 files named in the summary's acceptance criteria may appear in the output.
   - If `client.py` (or any of them) is still over 650 after the move, write one line to `pr_info/.blocked.txt` and stop.
6. **File removed:** `tests/jenkins_operations/test_client_credentials.py` no longer exists (`mcp__mcp-workspace__list_directory("tests/jenkins_operations")`).
7. **Compact diff:** `mcp__mcp-workspace__git(command="diff", args=["main"])` (compact) shows only moves, imports, the renamed names, patch targets and the allowed docstring edits.
8. **Commit:** `mcp__mcp-tools-py__run_format_code`, then `mcp__mcp-workspace__git_commit(paths=[...])` with every file listed under WHERE. Include the deleted old test path and the new one.

If a check cannot pass without editing moved code beyond the allowed edits, write one line to `pr_info/.blocked.txt` and stop.

## Commit message

```
refactor(jenkins): move credentials code from client.py to credentials.py
```
