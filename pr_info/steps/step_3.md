# Step 3 — Remove the truststore `ImportError` guards

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_3.md`.
> Update/delete the tests first, then the implementation. Run pylint, mypy,
> pytest (unit marker filter from the summary), lint-imports and vulture; all must pass.
> Run `run_format_code`, then make exactly one commit.

## Precondition

If `truststore` is not listed in `[project] dependencies` of `pyproject.toml`, write one line to
`pr_info/.blocked.txt` and stop.

## WHERE

- `src/mcp_coder/utils/ssl_setup.py`
- `src/mcp_coder/llm/providers/langchain/_http.py`
- `src/mcp_coder/llm/providers/langchain/_exceptions.py`
- `src/mcp_coder/cli/commands/verify_sections.py`
- `.importlinter` (`truststore_isolation` comment)
- Tests: `tests/utils/test_ssl_setup.py`, `tests/llm/providers/langchain/test_langchain_http.py`,
  `tests/cli/commands/test_verify_sections_config.py`,
  `tests/llm/providers/langchain/test_langchain_diagnostics.py`

## WHAT

- `ssl_setup.ensure_truststore()` — signature unchanged. Import stays inside the function, no
  `try/except`. Module and function docstrings: drop "Optional" / "if available" /
  "No-op if truststore is not installed".
  ```python
  import truststore  # pylint: disable=import-outside-toplevel
  truststore.inject_into_ssl()
  ```
- `_http.create_ssl_context() -> ssl.SSLContext` — import inside, no `try/except`; always returns
  `truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)` and logs `"SSL context: truststore (OS certificate store)"`.
  Update the module docstring and the `create_*_http_client` docstrings ("truststore-backed (or default)"
  → "truststore-backed").
- `_exceptions.py`: delete `_truststore_available()`. `format_diagnostics` emits
  `"Truststore active: True"` unconditionally; docstring says it reports truststore (always active).
- `verify_sections._print_environment_section`: import only `_proxy_configured`; the row reads
  `f"SSL context: truststore (OS certificate store); proxy: {proxy}"`. Remove the comment about
  `_truststore_available()`.
- `.importlinter` `truststore_isolation` comment: `_http` builds an explicit `SSLContext` per
  client; drop the "_exceptions … diagnostic probe" wording. `ignore_imports` unchanged.

## HOW

Tests keep patching `sys.modules["truststore"]` with a `MagicMock`; the function-local import is
what makes that work, so do not move the import to module level.

## ALGORITHM

None (pure removal).

## DATA

`format_diagnostics(exc) -> str` still has the three lines `Error category`, `Proxy configured`,
`Truststore active: True` (+ optional proxy hint).

## Tests (do first)

Delete (they simulate truststore missing):
- `tests/utils/test_ssl_setup.py::TestEnsureTruststore::test_noop_when_truststore_not_installed`
- `tests/llm/providers/langchain/test_langchain_http.py::TestCreateSslContext::test_returns_default_context_when_truststore_missing`
- `tests/llm/providers/langchain/test_langchain_http.py::TestCreateSslContext::test_logs_default_context_type`
- `tests/cli/commands/test_verify_sections_config.py::...::test_truststore_missing_names_default_context`
- `tests/llm/providers/langchain/test_langchain_diagnostics.py::...::test_truststore_not_available_omits_install_hint`

Rewrite (they patch or import `_truststore_available`):
- `test_verify_sections_config.py::test_truststore_available_names_truststore`: no patch; assert
  `"SSL context: truststore (OS certificate store)"` in the row.
- `test_verify_sections_config.py::test_row_uses_the_real_predicates`: assert the row names
  truststore **and** `isinstance(create_ssl_context(), truststore.SSLContext)` (import
  `create_ssl_context` from `mcp_coder.llm.providers.langchain._http`), so the row and the HTTP
  client agree.
- `test_langchain_diagnostics.py::test_truststore_available`: no patch; assert
  `"Truststore active: True"` in `format_diagnostics(exc)`.

## Done when

- No `except ImportError` around a truststore import in `src/`; no `_truststore_available` anywhere.
- All checks pass; one commit.
