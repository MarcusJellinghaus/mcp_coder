# Step 1 — Move `JenkinsError` to `client_base.py` and rewrite its importers

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md` exactly.
> This is a pure move (rules: `.claude/knowledge_base/refactoring_principles.md`): move
> `JenkinsError` unchanged into the new module `src/mcp_coder/jenkins_operations/client_base.py`
> and rewrite every import of `JenkinsError` from `mcp_coder.jenkins_operations.client` to
> `jenkins_operations.client_base`. Change nothing else. Run the project's checks, then commit
> once.

## Precondition

If `src/mcp_coder/jenkins_operations/client_base.py` already exists, or `class JenkinsError`
is not defined in `src/mcp_coder/jenkins_operations/client.py`, write one line to
`pr_info/.blocked.txt` and stop.

## WHERE

- New: `src/mcp_coder/jenkins_operations/client_base.py`
- Modified: `src/mcp_coder/jenkins_operations/client.py`, `src/mcp_coder/jenkins_operations/__init__.py`
- Modified (import line only): the 3 other source files and 20 test files listed under
  "Files" in `summary.md`.

## WHAT

`client_base.py` after this step:

```python
"""Shared core of the Jenkins client."""


class JenkinsError(Exception):
    """...docstring unchanged..."""
```

No new functions. No logger yet (step 2 adds it together with the code that uses it).

## HOW

- `client.py`: delete `class JenkinsError`; add `from .client_base import JenkinsError`
  (relative, among the other `.` imports). `create_jenkins_client`, `_info_item` and `_T` stay.
- `__init__.py`: replace

  ```python
  # Client and exception
  from .client import JenkinsClient, JenkinsError
  ```

  with

  ```python
  # Client
  from .client import JenkinsClient

  # Exception
  from .client_base import JenkinsError
  ```

  `__all__` unchanged. Do not export anything new.
- Each of the other 23 importers: only `JenkinsError` moves. Rule, the same for every file:
  - remove `JenkinsError` from the `...client import ...` statement (single-line or
    parenthesised), keeping the other names there;
  - drop that statement entirely if `JenkinsError` was its only name;
  - add `JenkinsError` on its own `...client_base import JenkinsError` line, in the same
    style (absolute or relative) as the file's existing import.
- Tool: `mcp__mcp-tools-py__move_symbol(source_file=".../client.py", symbol_names=["JenkinsError"],
  dest_file=".../client_base.py", dry_run=True)` first. Apply it if the preview only moves the
  class and rewrites imports; otherwise make the same edits by hand. Then fix up by hand
  whatever the tool left different from the rules above (relative import in `client.py`,
  the `__init__.py` comment split, module docstring).
- Format the code before committing.

## ALGORITHM

```
count_before = collect-only test count of tests/jenkins_operations + the 11 other edited test files
create client_base.py with the module docstring; move class JenkinsError into it unchanged
client.py and __init__.py: import JenkinsError from .client_base
for each file importing JenkinsError from jenkins_operations.client: apply the import rule
search src/ and tests/ for JenkinsError imported from jenkins_operations.client (incl. "import (" form) -> none
count_after == count_before; project checks pass; commit
```

## DATA

No data-structure or return-value changes. `JenkinsError` is the same class (same name,
docstring, base `Exception`); only its module changes to `mcp_coder.jenkins_operations.client_base`.

## Checks required by the issue

- Collect-only test count (`--collect-only -q` on `tests/jenkins_operations` and the other
  edited test files) is identical before and after this step.
- A search of `src/` and `tests/` finds no import of `JenkinsError` from
  `mcp_coder.jenkins_operations.client` or relative `.client`, including the parenthesised
  multi-line form (`launch_bot.py`, `sources/jenkins.py`, `test_client.py`).

## Commit

`refactor(jenkins): move JenkinsError to client_base`
