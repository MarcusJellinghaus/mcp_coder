# Step 4 — Merge the duplicated "backend not configured" check

## LLM prompt

> Read `pr_info/steps/summary.md` (section "Backend check"), then implement `pr_info/steps/step_4.md`. Test first, then replace the two duplicated blocks in `_entry.py` with one helper. The error message and the lazy raise of `ask_langchain_stream` must not change. Finish with all checks green; this step is one commit.

## Precondition

`src/mcp_coder/llm/providers/langchain/_entry.py` exists and both `ask_langchain` and `ask_langchain_stream` contain the block `if not backend: raise ValueError("llm.langchain.backend not configured. ...")`. If not, write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- `src/mcp_coder/llm/providers/langchain/_entry.py`
- `tests/llm/providers/langchain/test_langchain_provider.py` (one new test in `TestAskLangchain`, after `test_raises_value_error_when_backend_not_configured`)

## WHAT

```python
def _require_backend(config: dict[str, str | None]) -> str:
    """Return the configured backend name.

    Args:
        config: LangChain configuration dict.

    Returns:
        ``config["backend"]``.

    Raises:
        ValueError: If no backend is configured.
    """
```

New test:

```python
def test_stream_raises_on_first_next_when_backend_not_configured(self) -> None:
    """ask_langchain_stream raises the same error, lazily, on the first next()."""
```

## HOW

1. **Test first.** Add the test above: patch `mcp_coder.llm.providers.langchain._entry._load_langchain_config` with `return_value={**self._make_config(), "backend": None}`; `gen = ask_langchain_stream("question")` must not raise; `pytest.raises(ValueError, match="llm.langchain.backend not configured")` around `next(gen)`. It passes against the current code (it pins the behaviour the refactor must keep). Existing guards: `test_raises_value_error_when_backend_not_configured` (non-stream) and `tests/llm/providers/test_langchain_session_guard.py` (lazy raise).
2. Add `_require_backend` to `_entry.py` above `_resolve_session_id`; its body is the moved `if not backend: raise ValueError(...)` block with the message text unchanged.
3. In both entry points replace
   ```python
   backend = config["backend"]
   if not backend:
       raise ValueError(...)
   ```
   with `backend = _require_backend(config)`. `config = _load_langchain_config()` stays at each call site (tests patch `_entry._load_langchain_config`). In `ask_langchain_stream` the call stays in the generator body, so nothing runs before the first `next()`.

## ALGORITHM

```
def _require_backend(config):
    backend = config["backend"]
    if not backend:
        raise ValueError("llm.langchain.backend not configured. ... env var.")  # text unchanged
    return backend
```

## DATA

Returns `str` (the non-empty backend name). `_ask_text` / `_ask_text_stream` keep accepting `str | None`; passing `str` is compatible.

## Checks (all must pass)

`run_format_code`, `run_pylint_check`, `run_pytest_check` (fast markers, `-n auto`; test count = previous + 1), `run_mypy_check`, `run_ruff_check`, `run_lint_imports_check`, `run_vulture_check`, `check_file_size`.

Commit message: `refactor(langchain): merge duplicated backend check into _require_backend (#518)`
