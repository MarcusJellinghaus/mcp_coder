# Summary — #318: Enforce ruff PLC0415 in `src/`

## Goal

Turn on ruff `PLC0415` (import outside top level) and make every function-local
import in `src/` either move to module level or carry an explicit reason:

```python
from x import y  # noqa: PLC0415  # <reason>
```

Allowed reasons (exact spelling, the acceptance search depends on it):

| Reason | Used for |
|---|---|
| `optional extra` | an import of a declared optional extra (outside the per-file-ignored langchain/mlflow modules) |
| `provider loading` | loading an LLM provider package on demand (`llm/interface.py`, `cli/commands/verify*.py`) |
| `import cycle` | a real runtime cycle, or the lazy side of a `TYPE_CHECKING` counterpart |
| `startup` | command dispatch in `cli/`, or a PEP 562 `__getattr__` lazy re-export |

On a multi-line import the comment goes on the **first** line (`from x import (  # noqa: ...`).

## Architectural / design changes

- **Lint policy:** `PLC0415` joins `[tool.ruff.lint] select`. Lazy imports become an
  explicit, reviewed decision instead of an accident. pylint's `C0415` stays disabled
  (pylint's `C` group is off); its `import-outside-toplevel` comments are removed
  because they suppress a rule that never runs.
- **Per-file ignores** where lazy imports *are* the design:
  `tests/**/*.py`, `tools/**`, `src/mcp_coder/llm/providers/langchain/**`
  (optional langchain extra), `src/mcp_coder/llm/mlflow_*.py` (optional mlflow extra).
- **Patch-target convention:** imports that were function-local only so tests could
  patch the *defining* module move to module level; tests now patch the name where it
  is **looked up** (the importing module). Example:
  `mcp_coder.utils.ssl_setup.ensure_truststore` → `mcp_coder.cli.main.ensure_truststore`.
- **No new runtime edges:** import-linter and pylint `R0401` already count
  function-local imports, so moving them up adds no new dependency edge. Command dispatch
  in `cli/main.py` (`check_branch_status`, `set_status`) and the `workflow_utils`
  `__getattr__` stay lazy (`# startup`), so #1545 (startup time) can build on them.
- No behaviour change, no new modules, no new tests. Test count stays the same.

## Steps

| Step | Content | Commit |
|---|---|---|
| 1 | Move the imports that have no reason to be local; repoint 2 tests | `refactor: move reason-less function-local imports to module level` |
| 2 | CLI and vscodeclaude: move the test-patching imports (`commands_vscodeclaude`, `cli.main`, `cli.utils`, `create_plan`, `fix_conflict`, `rebase`); repoint their tests | `refactor(cli): import at module level and patch where names are looked up` |
| 3 | icoder, llm, workflow_utils: move the test-patching imports (`cli.commands.icoder`, `icoder.env_setup`, `llm.interface`, `commit_operations`); repoint their tests | `refactor(icoder,llm): import at module level and patch where names are looked up` |
| 4 | Enable `PLC0415`, per-file ignores, `noqa` + reason on what stays, drop `import-outside-toplevel`, docs | `chore(ruff): enforce PLC0415 with documented reasons` |

## Files modified

### Step 1
- `src/mcp_coder/cli/commands/coordinator/commands_vscodeclaude.py` (`defaultdict` only)
- `src/mcp_coder/cli/commands/coordinator/core.py`
- `src/mcp_coder/config/label_config.py`
- `src/mcp_coder/workflows/vscodeclaude/config.py`
- `src/mcp_coder/workflows/vscodeclaude/issues.py`
- `src/mcp_coder/workflows/vscodeclaude/workspace.py`
- `src/mcp_coder/workflows/vscodeclaude/session_setup.py`
- `src/mcp_coder/icoder/ui/app.py` (`Color` only)
- `src/mcp_coder/cli/gh_parsers.py`
- `src/mcp_coder/utils/ssl_setup.py`
- `tests/workflows/vscodeclaude/test_workspace.py`
- `tests/utils/test_ssl_setup.py`

### Step 2
- `src/mcp_coder/cli/commands/coordinator/commands_vscodeclaude.py`
- `src/mcp_coder/cli/main.py` (`ensure_truststore` only)
- `src/mcp_coder/cli/utils.py`
- `src/mcp_coder/cli/commands/create_plan.py`
- `src/mcp_coder/cli/commands/fix_conflict.py`
- `src/mcp_coder/cli/commands/rebase.py`
- tests: `tests/cli/commands/coordinator/conftest.py`, `test_vscodeclaude_trust.py`,
  `test_vscodeclaude_cli.py`, `test_vscodeclaude_rate_limit.py`;
  `tests/workflows/vscodeclaude/test_explain.py`, `test_active_set_invariant.py`;
  `tests/cli/test_main.py`, `tests/cli/test_utils.py`;
  `tests/cli/commands/test_create_plan.py`, `test_fix_conflict.py`, `test_rebase.py`

### Step 3
- `src/mcp_coder/cli/commands/icoder.py`
- `src/mcp_coder/icoder/env_setup.py`
- `src/mcp_coder/llm/interface.py` (the 3 `prompt_loader` imports)
- `src/mcp_coder/workflow_utils/commit_operations.py`
- tests: `tests/icoder/conftest.py`, `test_cli_icoder.py`, `test_cli_icoder_resume.py`,
  `test_icoder_permission_wiring.py`, `test_env_setup.py`;
  `tests/llm/test_interface_copilot.py`, `test_interface_prompt_slots.py`,
  `test_interface_system_prompts.py`;
  `tests/workflow_utils/test_commit_operations.py`, `test_commit_operations_default_args.py`

### Step 4
- `pyproject.toml`
- `src/mcp_coder/cli/commands/verify.py`, `src/mcp_coder/cli/commands/verify_sections.py`
- `src/mcp_coder/cli/main.py`
- `src/mcp_coder/llm/interface.py`
- `src/mcp_coder/icoder/core/command_registry.py`, `src/mcp_coder/icoder/ui/app.py`,
  `src/mcp_coder/icoder/ui/widgets/output_log.py`
- `src/mcp_coder/llm/providers/claude/claude_code_cli.py`
- `src/mcp_coder/workflow_utils/__init__.py`
- `src/mcp_coder/llm/providers/langchain/agent.py`, `_http.py`, `_models.py`, `_preflight.py`
  (pylint comments only)
- `.claude/knowledge_base/python.md`
- `docs/repository-setup/quality-and-security-checks.md`

No files are created or deleted.

## Checks per step

`run_format_code`, `run_ruff_check`, `run_pylint_check`, `run_mypy_check`,
`run_pytest_check` (`-n auto`, unit-marker filter from CLAUDE.md),
`run_lint_imports_check`, `run_tach_check`. Step 1 records the pytest pass count before
its changes in the `Baseline pass count` line below; every step's pass count must equal it.

<!-- Step 1 adds here: Baseline pass count: N -->

