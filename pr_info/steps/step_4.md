# Step 4 — import-linter: pin `langchain_ollama`, `ollama`, `google`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_4.md`.
> Configuration-only change: no tests to write; `run_lint_imports_check` is the test.
> Run lint-imports, pylint, mypy and pytest (unit marker filter from the summary); all must pass.
> Run `run_format_code`, then make exactly one commit.

## WHERE

`.importlinter` only.

## WHAT

1. `[importlinter:contract:langchain_library_isolation]`
   - `forbidden_modules` += `langchain_ollama`
   - `ignore_imports` += `mcp_coder.llm.providers.langchain.** -> langchain_ollama`
   - Comment: list all five libraries (`langchain_core`, `langchain_openai`,
     `langchain_google_genai`, `langchain_anthropic`, `langchain_ollama`).
2. `[importlinter:contract:langchain_vendor_sdk_isolation]`
   - `forbidden_modules` += `ollama`, `google`
   - `ignore_imports` += `mcp_coder.llm.providers.langchain.** -> ollama`,
     `mcp_coder.llm.providers.langchain.** -> google`
   - Comment: SDKs are `openai`, `anthropic`, `ollama`, `google.genai`; import-linter rejects an
     external subpackage such as `google.genai` as a forbidden module and folds it into its
     top-level package, so the contract forbids `google`. Also mention the ollama probes in
     `_models.py` / `_preflight.py` and the vendor error probes in `_exceptions.py` as the
     permitted importers.
3. `[importlinter:contract:permissions_leaf_isolation]`
   - `forbidden_modules` += `langchain_ollama` (next to the other `langchain_*` wrappers).

## HOW

Today the only importers are `ollama_backend.py` (`langchain_ollama`), `_models.py` / `_preflight.py`
(`ollama`), and `_models.py` / `_exceptions.py` (`google.genai`), all inside
`mcp_coder.llm.providers.langchain`, so every contract must stay KEPT.

## ALGORITHM / DATA

None.

## Failure action

If `run_lint_imports_check` reports a broken contract caused by an import outside
`mcp_coder.llm.providers.langchain`, or an error that a newly forbidden module cannot be found,
write one line to `pr_info/.blocked.txt` and stop.

## Done when

- `run_lint_imports_check` passes with the three new pins; other checks pass; one commit.
