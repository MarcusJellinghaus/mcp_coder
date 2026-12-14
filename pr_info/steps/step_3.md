# Step 3 — local gates and rebase without pylint: test mocks, rules text, docs

See [summary.md](./summary.md) (issue #1860, scope 3, decisions 5, 7, 8).

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_3.md`). Implement
> step 3 only: align the rebase test mocks with the new rebase grants, then update
> `.claude/CLAUDE.md`, `.claude/knowledge_base/python.md` and the docs listed below so none
> says the local gates or rebase run pylint. Run the project's required checks, including
> the full unit suite. One commit.

## Test first (decision 7)

1. `tests/workflows/rebase/test_rebase_permissions.py` — `_PYTHON_PERMS` becomes:

   ```python
   _PYTHON_PERMS = [
       "mcp__mcp-tools-py__run_mypy_check",
       "mcp__mcp-tools-py__run_ruff_check",
       "mcp__mcp-tools-py__run_pytest_check",
   ]
   ```

2. `tests/cli/commands/test_rebase.py` — the `llm_permissions` patch in
   `test_execute_rebase_passes_args_and_returns_exit_code`:
   `return_value=["mcp__mcp-tools-py__run_pylint_check"]` →
   `return_value=["mcp__mcp-tools-py__run_mypy_check", "mcp__mcp-tools-py__run_ruff_check", "mcp__mcp-tools-py__run_pytest_check"]`.
   Adjust any assertion in that test that names the old grant.

3. Do **not** change `tests/workflows/rebase/test_prompt.py::test_rendered_prompt_python_toolkit`
   (it asserts only tools every mcp-tools-py version grants).

No production change is needed: `rebase_permissions.py` already builds grants from
`llm_permissions`. Run these two test files; they must pass.

## WHERE / WHAT / HOW — rules text

### `.claude/CLAUDE.md` ("Code quality checks" → **Pylint**)

Replace the paragraph with:

> **Pylint:** runs in CI only, on every push — not per change, and not in the local check
> gates (`implement_final`, `mcp-coder rebase`). Run `mcp__mcp-tools-py__run_pylint_check`
> only when CI reports a pylint finding, or when the issue or the user asks for it. A check
> list in a plan step or tracker sub-task does not count as asking.

### `.claude/knowledge_base/python.md` ("Tools by purpose" → **Checks**) — decision 5

Deployed to other repos by `mcp-coder init`: no CI job names, no mcp-coder paths. Replace the
bullet with:

> - **Checks:** mypy, ruff, pylint (`run_mypy_check`, `run_ruff_check`, `run_pylint_check`).
>   pylint is not part of the local check gates. Run it only when CI reports a pylint
>   finding, or when the issue or the user asks for it.

## WHERE / WHAT / HOW — docs

- `docs/configuration/toolkits.md`
  - Depth table (`check` rows); timeout column unchanged:

    ```
    | `check` | `quick` | mypy, ruff | mypy, pylint 600 s; others 120 s |
    | | `standard` | same as `quick` | |
    | | `full` | + pylint, vulture, lint-imports, tach, bandit, deptry | |
    ```

  - mcp-tools-py example (decision 8): replace
    `# Optional: relax the implement gate` + `implement_final = ["check@quick", "test@quick"]`
    with `# Optional: turn the implement gate off` + `implement_final = []`
    (keep the `[tool.mcp-coder.toolkit.bindings]` header).
- `docs/migration/multi-language.md`
  - `**Relax the gate per repo:** ...` → `**Turn the gate off per repo:** `implement_final = []`.`
  - Delete the `**pylint required.**` bullet (`check@standard` no longer runs pylint).
  - Leave the "Repos without mypy" bullet as is (still true).
- `docs/architecture/architecture.md` (Quality gates): `pylint runs in the `implement_final`
  gate, in `mcp-coder rebase` and in CI.` → `pylint runs in CI on every push; it is not part
  of the local gates.`
- `docs/repository-setup/claude-code.md`: example tools
  `` `run_pylint_check`, `run_pytest_check`, `run_mypy_check` `` →
  `` `run_ruff_check`, `run_pytest_check`, `run_mypy_check` ``.
- `docs/processes-prompts/refactoring-guide.md`: remove the
  `mcp__mcp-tools-py__run_pylint_check` line from the post-refactor MCP check list.

## ALGORITHM / DATA

None. Mock data: the three grant strings above.

## Done when

- Both rebase test files pass with the new grants.
- No file listed here says pylint runs in `implement_final`, `check@standard`, or rebase.
- `.claude/knowledge_base/python.md` names no CI job and no mcp-coder-only path
  (`tests/cli/commands/test_init_deployed_paths.py` passes).
- The project's required checks pass, including the full unit suite.
