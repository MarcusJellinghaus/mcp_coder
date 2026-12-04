# Step 4 — Enforce PLC0415 with documented reasons

Read `pr_info/steps/summary.md` first (reason table and comment format).

## LLM prompt

> Implement step 4 of `pr_info/steps/summary.md` as described in `pr_info/steps/step_4.md`.
> Select `PLC0415` in ruff with the listed per-file ignores, put
> `# noqa: PLC0415  # <reason>` on every remaining hit ruff reports in `src/`, remove all
> `import-outside-toplevel` pylint comments, fix the `workflow_utils/__init__.py`
> docstrings, add the two doc lines, run all checks and the acceptance searches, and make
> exactly one commit.

## Tests first

No new tests. The "test" is ruff itself: after the `pyproject.toml` edit,
`run_ruff_check(target_directories=["src", "tests", "tools"])` reports the hits that
still need a reason. Work until it passes.

## WHERE / WHAT

### 1. `pyproject.toml`

In `[tool.ruff.lint] select`, after `"PLE2502"`:

```toml
    # PLC0415 import-outside-top-level: a function-local import in src/ needs
    # `# noqa: PLC0415  # <reason>` (optional extra, provider loading, import cycle, startup).
    "PLC0415",
```

In `[tool.ruff.lint.per-file-ignores]`:
- add `"PLC0415"` to the `"tests/**/*.py"` list and to the `"tools/**"` list;
- add, with a one-line comment (optional extras are imported lazily by design):
  ```toml
  "src/mcp_coder/llm/providers/langchain/**" = ["PLC0415"]
  "src/mcp_coder/llm/mlflow_*.py" = ["PLC0415"]
  ```

### 2. `noqa` + reason on every remaining hit

Format: `# noqa: PLC0415  # <reason>` (two spaces before each `#`), on the **first** line
of the import statement. Use ruff's output as the list; expected sites:

| File | Imports | Reason |
|---|---|---|
| `cli/commands/verify.py` | `verify_langchain`, `verify_mcp_servers`, `BASE_EXTRA` (`_product`), `classify_connection_error`/`format_diagnostics` (`_exceptions`) | `provider loading` |
| `cli/commands/verify_sections.py` | `_proxy_configured` (`_exceptions`; replace its `# pylint: disable=import-outside-toplevel`), `_load_langchain_config`, `BACKEND_EXTRAS`, `_BACKEND_PACKAGES`/`_check_package_installed` | `provider loading` |
| `llm/interface.py` | the 5 remaining provider imports (`providers.langchain` ×2, `providers.copilot` ×2, `claude_code_cli_streaming`) — they already have `# noqa: PLC0415`; append the reason. Reorder `# lazy import  # noqa: PLC0415` to `# noqa: PLC0415  # provider loading` | `provider loading` |
| `cli/main.py` | `execute_check_branch_status`, `execute_set_status` | `startup` |
| `workflow_utils/__init__.py` | `from . import commit_operations`, `from .label_transitions import update_workflow_label` in `__getattr__` | `startup` |
| `icoder/core/command_registry.py` | 4 `register_*` imports (leave the existing `# Import here to avoid circular imports` comment as is) | `import cycle` |
| `icoder/ui/app.py` | `render_startup_banner`, `replay_log` | `import cycle` |
| `icoder/ui/widgets/output_log.py` | `DetailModal` | `import cycle` |
| `llm/providers/claude/claude_code_cli.py` | `claude_code_cli_streaming` import: first line becomes `from .claude_code_cli_streaming import (  # noqa: PLC0415  # import cycle  # pylint: disable=cyclic-import` — keep the `cyclic-import` disable | `import cycle` |

If ruff reports a hit not in this table, give it the matching reason from the summary's
reason table; if none of the four reasons fits, write one line naming the site to
`pr_info/.blocked.txt` and stop.

### 3. Remove `import-outside-toplevel` pylint comments

- Delete `# pylint: disable=import-outside-toplevel` on `langchain/agent.py`,
  `langchain/_http.py` (3), `langchain/_models.py` (`openai`, `anthropic`), and the
  `verify_sections.py` site (replaced in 2.).
- Where combined (`import-outside-toplevel,import-error` in `_models.py` ×3,
  `_preflight.py` ×1) keep `# pylint: disable=import-error`.
- Leave every `# pylint: disable=cyclic-import` unchanged (`claude_code_cli.py`,
  `langchain/_config_diagnostics.py`).

### 4. `workflow_utils/__init__.py` docstrings

The module docstring's "Note: commit_operations is imported lazily to avoid circular
imports ..." and the `__getattr__` docstring ("to avoid circular imports") are false.
Reword both: the names are resolved lazily so importing the package doesn't load
`commit_operations` (LLM stack) and `label_transitions` at startup.

### 5. Docs

- `.claude/knowledge_base/python.md`, Conventions, right after the
  "Conditional imports only for declared optional extras" bullet, one bullet, generic
  (the file is deployed to other repos; no `docs/` links):
  ```markdown
  - **Function-local imports need a reason** (repos selecting ruff `PLC0415`): import at module level; otherwise mark the import's first line `# noqa: PLC0415  # <reason>` with one of `optional extra`, `provider loading`, `import cycle`, `startup`. Don't import inside a function just so tests can patch the defining module — patch the name where it is looked up.
  ```
- `docs/repository-setup/quality-and-security-checks.md` (Ruff section, ~line 62):
  add `PLC0415` to the list of selected rules, e.g. "`PLW1510`, `PLE2502`, `PLC0415`
  (function-local imports need a `noqa` reason) and `I`".

## ALGORITHM

```
edit pyproject.toml (select + per-file ignores)
hits = run_ruff_check(select=["PLC0415"], target_directories=["src"])
for hit in hits: add "# noqa: PLC0415  # <reason>" on the import's first line
remove import-outside-toplevel comments (keep import-error / cyclic-import)
fix workflow_utils docstrings; add doc lines; run_format_code; run checks + searches
```

## DATA

None.

## Acceptance searches (all must hold)

- `run_ruff_check(target_directories=["src", "tests", "tools"])` passes.
- `search_files(pattern="noqa: PLC0415", glob="src/**/*.py")`: every hit matches
  `noqa: PLC0415  # (optional extra|provider loading|import cycle|startup)`.
- `search_files(pattern="import-outside-toplevel")` over the repo: no hits in `src/`,
  `tests/`, `tools/`.
- `search_files(pattern="cyclic-import", glob="src/**/*.py")`: the same 2 hits as before.
- Run the formatter after adding the comments, then re-check that no `noqa` landed on a
  closing `)` line (the formatter may re-wrap long first lines; if it moves the comment,
  shorten the line rather than accept the moved comment).

## Checks

`run_format_code`, `run_ruff_check`, `run_pylint_check`, `run_mypy_check`,
`run_pytest_check` (unit markers, `-n auto`; same pass count as the
`Baseline pass count` line in `summary.md`),
`run_lint_imports_check`, `run_tach_check`, `check_file_size`.

## Commit

`chore(ruff): enforce PLC0415 with documented reasons`
