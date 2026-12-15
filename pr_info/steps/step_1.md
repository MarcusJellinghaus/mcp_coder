# Step 1 — Exit-neutral failures render `[WARN]`

Read `pr_info/steps/summary.md` first (section "Output changes"). `_compute_exit_code` is still in place in this
step, so **no exit code changes**; only markers change.

## LLM prompt

> Implement step 1 of `pr_info/steps/summary.md` as described in `pr_info/steps/step_1.md`.
> Write the tests first, then the code. Failures that never affected the exit code (MLflow not installed /
> disabled, `available_models`, a missing required ENVIRONMENT package, for-completeness MCP sections) must
> print `[WARN]` instead of `[ERR]`. Do not touch `_compute_exit_code`. One commit.

## WHERE

- `src/mcp_coder/cli/commands/verify_formatting.py` — `_format_section`, `_format_mcp_section`, `_format_claude_mcp_section`
- `src/mcp_coder/cli/commands/verify_sections.py` — `_print_environment_section`
- `src/mcp_coder/cli/commands/verify.py` — call sites for MLflow and LLM PROVIDER DETAILS
- `docs/repository-setup/github.md` (#499, already wrong on `main`):
  - GITHUB SECURITY example block: failing rows show `[WARN]` instead of `[ERR]`.
  - The HTTP 403 line: `[WARN] scope missing or Advanced Security not enabled`; reword the 403 vs 404 contrast —
    both are `[WARN]`, they differ only in the value text. Keep the "report-only and exit-neutral" sentence.
    The file (737 lines) stays under the 750-line limit.
- Tests: `tests/cli/commands/test_verify_format_section_basic.py`, `test_verify_format_mcp_section.py`,
  `test_verify_mcp_orchestration.py`, `test_verify_sections.py`, `test_verify_alignment.py`, and any test asserting
  `MLflow installed [ERR]`, `MLflow enabled [ERR]`, `Available models [ERR]` or `[ERR]` in a "for completeness" section.

## WHAT

```python
def _format_section(
    result: dict[str, Any],
    symbols: dict[str, str],
    *,
    warn_keys: frozenset[str] = frozenset(),
) -> list[Line]: ...

# verify.py, module level (moves to mlflow_section.py in step 23)
_MLFLOW_WARN_KEYS: frozenset[str] = frozenset({"installed", "enabled"})
# verify.py, module level (moves to llm_provider.py in step 23)
_LANGCHAIN_WARN_KEYS: frozenset[str] = frozenset({"available_models"})
```

## HOW

- `verify.py`: `_format_section(mlflow_result, symbols, warn_keys=_MLFLOW_WARN_KEYS)` and
  `_format_section(langchain_result, symbols, warn_keys=_LANGCHAIN_WARN_KEYS)`.
- `_format_mcp_section` / `_format_claude_mcp_section`: a not-ok server uses `symbols["warning"]` when
  `for_completeness` is True.
- `_print_environment_section`: a missing required package prints `STATUS_SYMBOLS["warning"]`, value unchanged.

## ALGORITHM (`_format_section` marker)

```
if ok is True:   symbol = success
elif ok is False: symbol = warning if key in warn_keys else failure
else:            symbol = warning
hint row: unchanged condition (ok is False and "install_hint" in entry)  # MLflow pip hint stays
```

## DATA

No new data structures. Row text is unchanged; only markers change.

## Tests (write first)

- `_format_section` with `warn_keys={"installed"}` and `{"ok": False, "value": "not installed", "install_hint": "pip install x"}`
  → `[WARN]` row followed by the `-> pip install x` hint row; a key outside `warn_keys` still `[ERR]`.
- `_format_mcp_section(..., for_completeness=True)` / `_format_claude_mcp_section(..., for_completeness=True)` with a
  failing server → `[WARN]`; with `for_completeness=False` → `[ERR]`.
- ENVIRONMENT with a required package missing → `[WARN]` (flip the existing `[ERR]` assertions in
  `test_verify_sections.py` and `test_verify_alignment.py`).
- End-to-end: MLflow not installed / disabled renders `[WARN]`; exit code unchanged (0).
