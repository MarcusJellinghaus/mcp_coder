# Step 4 — LLM session turn → `rebase_session.py` (new)

## LLM prompt

> Read `pr_info/steps/summary.md` (conventions apply), then implement this step
> (`pr_info/steps/step_4.md`). Pure move: change nothing inside moved code. Produce exactly one
> commit.

## WHERE

- `src/mcp_coder/workflows/rebase.py` — source
- `src/mcp_coder/workflows/rebase_session.py` — **new**
- `tests/workflows/rebase/test_llm_steps.py` — loses the session tests
- `tests/workflows/rebase/test_session.py` — **new**

## WHAT

Moved unchanged:

```python
def _prompt_in_session(
    prompt: str,
    session_id: str | None,
    *,
    project_dir: Path,
    provider: str,
    env_vars: dict[str, str],
    mcp_config: str | None,
    settings_file: str | None,
    step_name: str,
    bash_grants: Sequence[str] | None = None,
) -> tuple[str, str | None]: ...
```

Test-side moves (verbatim) from `test_llm_steps.py` to `test_session.py`: `_response`,
`_call_prompt_in_session`, `TestPromptInSession` (10 tests).

## HOW

### Tests first

1. `test_session.py` (new): module docstring (e.g. "Unit tests for the resumable rebase LLM turn in
   ``workflows/rebase_session.py``; ``prompt_llm``, ``store_session`` and
   ``get_branch_name_for_logging`` are mocked."); imports `logging`, `Path`, `Any`, `MagicMock`,
   `patch`, `pytest`, `LLM_INACTIVITY_TIMEOUT_SECONDS`, and `_prompt_in_session` from
   `mcp_coder.workflows.rebase_session`.
2. Retarget **every** patch string in the moved code:
   `"mcp_coder.workflows.rebase.prompt_llm"`, `".store_session"`, `".get_branch_name_for_logging"`
   → `"mcp_coder.workflows.rebase_session.<same name>"` — in `_call_prompt_in_session` **and** the
   inline `with` block of `test_bash_grants_default_none_and_forwarded`.
   (`get_branch_name_for_logging` stays imported in `rebase.py`, so a missed retarget there passes
   silently.)
3. Both `caplog.at_level(logging.WARNING, logger="mcp_coder.workflows.rebase")` in the moved tests →
   `logger="mcp_coder.workflows.rebase_session"` (a miss can pass silently via the root handler).
4. `test_llm_steps.py`: delete the moved code; remove `_prompt_in_session` from the
   `from mcp_coder.workflows.rebase import (...)` (delete that statement once empty), then delete
   whatever other imports `mcp__mcp-tools-py__run_ruff_check` reports unused (F401) — no hand list;
   remove the session names from its docstring (names only).

### Source

5. `move_symbol(source_file="src/mcp_coder/workflows/rebase.py", symbol_names=["_prompt_in_session"],
   dest_file="src/mcp_coder/workflows/rebase_session.py", dry_run=True)`, review, then run.
6. Fix-up:
   - `rebase_session.py`: module docstring (e.g. "One resumable LLM turn of the ``mcp-coder rebase``
     workflow, persisted under ``.mcp-coder/rebase_sessions``."); `import logging` and its own
     `logger = logging.getLogger(__name__)` — remove any `from mcp_coder.workflows.rebase import logger`
     (cycle). Imports: `Sequence`, `Path`, `prompt_llm`, `store_session`,
     `get_branch_name_for_logging`, `LLM_INACTIVITY_TIMEOUT_SECONDS`.
   - `rebase.py`: `from mcp_coder.workflows.rebase_session import _prompt_in_session`; unqualified
     call sites (the `patched` fixture and `test_rebase_automated.py` replace it on `rebase.py`).
     `get_branch_name_for_logging` stays imported (used by `run_rebase_workflow`). Delete imports
     ruff reports unused (expected: `prompt_llm`, `store_session`, `LLM_INACTIVITY_TIMEOUT_SECONDS`,
     `Sequence`).

## ALGORITHM

None — pure move.

## DATA

Unchanged: `(response_text, new_session_id)`; a missing id keeps the passed-in `session_id`.

## Checks / commit

- `run_format_code`, `run_ruff_check`, `run_mypy_check`.
- pytest, unit filter, `extra_args=["tests/workflows/rebase"]`; then `markers=["git_integration"]`.
- If a moved test cannot pass with import / patch-target / logger-name edits only: write one line
  to `pr_info/.blocked.txt` and stop.
- Commit: `refactor(rebase): move LLM session turn to rebase_session (#1690)`.
