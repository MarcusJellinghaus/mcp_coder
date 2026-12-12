# Step 2 — Add `JenkinsClientBase` and move the shared client core

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md` exactly.
> Step 1 is done: `JenkinsError` lives in `src/mcp_coder/jenkins_operations/client_base.py`.
> This is a pure move by hand (methods can't be moved with `move_symbol`; rules:
> `.claude/knowledge_base/refactoring_principles.md`): add `class JenkinsClientBase` to
> `client_base.py`, move `base_url`, `probe_session`, `_wrap_jenkins_error` and `_get_json`
> (and `_T`) into it unchanged, and make `JenkinsClient` extend it. No other edits beyond the
> ones listed in this step. Run the project's checks plus the ones the issue requires, then
> commit once.

## WHERE

- Modified: `src/mcp_coder/jenkins_operations/client_base.py`
- Modified: `src/mcp_coder/jenkins_operations/client.py`
- No test file changes.

## WHAT

`client_base.py` after this step, in this order:

```python
"""Shared core of the Jenkins client."""          # unchanged from step 1

import logging
from collections.abc import Callable
from typing import Any, TypeVar

from jenkins import Jenkins, JenkinsException, NotFoundException
from requests import Session

from .diagnostics import (
    AUTH_FAIL_RE,
    clean_jenkins_message,
    diagnose_403,
    diagnose_404,
    diagnose_artifact_404,
    diagnose_build_404,
    extract_jenkins_error,
)

logger = logging.getLogger(__name__)

_T = TypeVar("_T")                                 # moved from client.py


class JenkinsError(Exception): ...                 # unchanged, from step 1


class JenkinsClientBase:
    """Shared core of JenkinsClient: server URL, probe session, error diagnosis, JSON requests.

    Subclasses set ``_client`` in ``__init__``.
    """

    _client: Jenkins

    @property
    def base_url(self) -> str: ...                 # moved unchanged
    @property
    def probe_session(self) -> Session: ...        # moved unchanged
    def _wrap_jenkins_error(self, exc: JenkinsException, context: str,
        job_path: str | None = None, build_number: int | None = None,
        relative_path: str | None = None) -> JenkinsError: ...   # moved unchanged
    def _get_json(self, item: str, query: str, context: str,
        parse: Callable[[dict[str, Any]], _T], job_path: str | None = None,
        build_number: int | None = None) -> _T: ...              # moved unchanged
```

Members keep their order from `client.py`. Bodies, docstrings, comments and pylint
disables move byte for byte.

`client.py` after this step:

```python
from .client_base import JenkinsClientBase, JenkinsError


class JenkinsClient(JenkinsClientBase):
    """...docstring unchanged..."""
    def __init__(...): ...                         # stays, sets self._client
    # all public methods stay, in their current order
```

## HOW

- `JenkinsError` and `_T` sit above the class: there is no `from __future__ import annotations`,
  so both are evaluated in the method annotations. `_client: Jenkins` is evaluated at class
  creation, so `Jenkins` is a runtime import in `client_base.py`.
- `client_base.py` must not import from `client.py`.
- `client.py` imports:
  - drop `Callable`, `TypeVar`, `NotFoundException`, `Session` and the `.diagnostics` names
    `AUTH_FAIL_RE`, `clean_jenkins_message`, `diagnose_403`, `diagnose_404`,
    `diagnose_artifact_404`, `diagnose_build_404`, `extract_jenkins_error`;
  - keep `import logging` and the module-level `logger = logging.getLogger(__name__)`
    (`start_job` and `get_console_output` still use `logger`), `re`, `Collection`, `Iterable`, `Any`, `cast`, `quote`, `Jenkins`, `JenkinsException`,
    `Request`, `HTTPError`, `log_function_call`, the `.builds`, `.credentials` and `.models`
    imports, and `http_error_hint`, `job_path_from_build_url`, `job_url_path` from `.diagnostics`;
  - extend step 1's `from .client_base import JenkinsError` to
    `from .client_base import JenkinsClientBase, JenkinsError`;
  - do not re-import `_T` or `TypeVar`.
- Do not add stub methods or an `__init__` to the base.
- Format the code before committing.

## ALGORITHM

```
count_before = collect-only test count of tests/jenkins_operations
add imports, logger, _T (cut from client.py) to client_base.py above JenkinsError
add class JenkinsClientBase (docstring, _client: Jenkins) below JenkinsError
cut base_url, probe_session, _wrap_jenkins_error, _get_json from JenkinsClient; paste into the base unchanged
client.py: class JenkinsClient(JenkinsClientBase); trim imports as listed under HOW
verify sizes, count_after == count_before, compact diff, all checks; commit
```

## DATA

No data-structure or return-value changes. `JenkinsClient` has the same public and private
members as before (four of them now inherited), the same constructor and the same patch
targets in `client.py` (`Jenkins`, `JenkinsClient`, `create_jenkins_client`).

## Precondition for committing

If `client.py` is still over 650 lines after the move, write one line to
`pr_info/.blocked.txt` and stop.

## Checks required by the issue

- `check_file_size(max_lines=650)` passes for `client.py` (~550 lines) and `client_base.py` (~205).
- Collect-only test count of `tests/jenkins_operations` is identical before and after this step.
- Compact diff of `client.py` and `client_base.py` against the base branch shows only moved
  blocks, import changes and the allowed edits listed in `summary.md`.
- Besides the project's standard checks, the issue requires pylint (R0401 cyclic-import),
  vulture, lint-imports and tach to pass.

## Commit

`refactor(jenkins): move shared client core to JenkinsClientBase`
