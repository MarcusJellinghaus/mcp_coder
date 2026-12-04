# Step 1 — Move reason-less function-local imports to module level

Read `pr_info/steps/summary.md` first.

## LLM prompt

> Implement step 1 of `pr_info/steps/summary.md` as described in `pr_info/steps/step_1.md`.
> Move only the imports listed here, repoint the two listed tests first (they must fail
> before the move and pass after it), run all checks, and make exactly one commit.
> Do not touch any other function-local import; steps 2–4 handle them.

## Precondition

Record the current pytest pass count (unit-marker filter from CLAUDE.md, `-n auto`):
add a line `Baseline pass count: N` under "Checks per step" in `pr_info/steps/summary.md`.
Steps 2–4 compare their pass count with that line.
If the baseline run fails, write one line to `pr_info/.blocked.txt` and stop.

## WHERE / WHAT

Each item: delete the import inside the function, add it to the module's top-level
imports. No function signatures change.

| File | Import moved to module level | Function it leaves |
|---|---|---|
| `src/mcp_coder/cli/commands/coordinator/commands_vscodeclaude.py` | `from collections import defaultdict` | `_build_cached_issues_by_repo` (only this one; the `issues`/`status` imports are step 2) |
| `src/mcp_coder/config/label_config.py` | `from importlib import resources` | (line ~157) |
| `src/mcp_coder/cli/commands/coordinator/core.py` | `from ....config.label_config import get_labels_config_path` | 2 sites (lines ~53, ~108) → one top-level import |
| `src/mcp_coder/workflows/vscodeclaude/config.py` | `from ...config.label_config import get_labels_config_path` | (line ~27) |
| `src/mcp_coder/workflows/vscodeclaude/issues.py` | `from ...config.label_config import get_labels_config_path` | (line ~40) |
| `src/mcp_coder/workflows/vscodeclaude/workspace.py` | `import os`; `from .templates import GITIGNORE_ENTRY, LAUNCHER_POSIX, LAUNCHER_WINDOWS, TASKS_JSON_TEMPLATE, ...` (all names of the 4 local `.templates` imports, merged into one) | lines ~124, ~400, ~537, ~614, ~699 |
| `src/mcp_coder/workflows/vscodeclaude/session_setup.py` | `from .templates import (...)` incl. `UNTRUSTED_REVIEW_PROMPT` (both local imports merged) | lines ~202, ~311 |
| `src/mcp_coder/icoder/ui/app.py` | `from textual.color import Color` | (line ~263) — leave the `startup` / `replay` imports (real cycles, step 4) |
| `src/mcp_coder/cli/gh_parsers.py` | `build_set_status_epilog` import | (line ~141, inside the set-status parser builder) |
| `src/mcp_coder/utils/ssl_setup.py` | `import truststore` | `ensure_truststore` — the `# pylint: disable=import-outside-toplevel` comment disappears with the line |

## Tests first (TDD)

These two repoints fail before the move (the attribute doesn't exist on the importing
module yet) and pass after it:

1. `tests/workflows/vscodeclaude/test_workspace.py::...::test_create_vscode_task_writes_no_crlf_bytes`
   - `"mcp_coder.workflows.vscodeclaude.templates.TASKS_JSON_TEMPLATE"`
     → `"mcp_coder.workflows.vscodeclaude.workspace.TASKS_JSON_TEMPLATE"`.
   - Without this the CRLF test passes but checks nothing (the module-level name in
     `workspace` would no longer be the patched one).
2. `tests/utils/test_ssl_setup.py`: replace every
   `patch.dict("sys.modules", {"truststore": mock_truststore})`
   with `patch("mcp_coder.utils.ssl_setup.truststore", mock_truststore)`.
   Keep the same mock and assertions; keep the autouse `_reset_injected` fixture.

No other test targets these names (a search for `label_config.get_labels_config_path`,
`build_set_status_epilog` patches and `textual.color` patches in `tests/` returns
nothing). `tests/llm/providers/langchain/test_langchain_http.py` keeps its
`sys.modules["truststore"]` patch: `_http.py` is not changed.

## HOW

- Add each import into the existing top-level import block, then run
  `run_ruff_fix(select=["I"])` so ruff `I001` sorts it. Then `run_format_code`.
- Merge duplicate `from .templates import ...` into one statement per module.

## ALGORITHM

```
for each (file, import) in table:
    delete local import line(s) inside the function
    add import to the top-level block (merge with same-module import if present)
run_ruff_fix(select=["I"]); run_format_code
```

## DATA

None — no return values or data structures change.

## Guards

- `workflows/vscodeclaude/workspace.py` is 735 lines (limit 750). Removing 5 local
  imports and adding one merged block must not grow it. Run `check_file_size`; if it
  exceeds 750, write one line to `pr_info/.blocked.txt` and stop.
- If any moved import raises `ImportError` / a partially initialised module error at
  import time (`tests/test_module_imports.py` or pytest collection), write one line
  naming the import to `pr_info/.blocked.txt` and stop.

## Checks

`run_format_code`, `run_ruff_check`, `run_pylint_check`, `run_mypy_check`,
`run_pytest_check` (unit markers, `-n auto`; same pass count as the
`Baseline pass count` line in `summary.md`),
`run_lint_imports_check`, `run_tach_check`, `check_file_size`.

## Commit

`refactor: move reason-less function-local imports to module level`
