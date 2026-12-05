# Step 1 — Hub packages, architecture rules, docs

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md` exactly.
> Create the four package files, edit `.importlinter`, `tach.toml` and the two docs,
> run the contract probes in the verification table (temporary edits, each reverted),
> then run all checks. Do not commit: write the commit message to `pr_info/.commit_message.txt`.

## Preconditions

- `src/mcp_coder/hub/` and `tests/hub/` don't exist yet. If either exists, write one line to `pr_info/.blocked.txt` and stop.
- `mcp__mcp-tools-py__run_lint_imports_check` and `mcp__mcp-tools-py__run_tach_check` pass before any edit. If not, write one line to `pr_info/.blocked.txt` and stop.

## WHERE

| File | Action |
|---|---|
| `src/mcp_coder/hub/__init__.py` | create |
| `src/mcp_coder/hub/core/__init__.py` | create |
| `src/mcp_coder/hub/ui/__init__.py` | create |
| `tests/hub/__init__.py` | create (empty file, like `tests/icoder/__init__.py`) |
| `.importlinter` | modify |
| `tach.toml` | modify |
| `docs/architecture/architecture.md` | modify (§5) |
| `docs/architecture/enforcement.md` | modify ("Layers", "Third-party wrappers") |

## WHAT

No functions, classes or imports. Each package file holds only a module docstring that states its role and its import rule.

`src/mcp_coder/hub/__init__.py`:

```python
"""Hub window behind `mcp-coder hub`: one view over all active issues.

Presentation layer, sibling of `cli` and `icoder`. Never imports `cli`.
"""
```

`src/mcp_coder/hub/core/__init__.py`:

```python
"""Hub engine: sources, cycles, snapshot, row assessment and actions.

No Qt, no Textual, no `hub.ui`. Every decision lives here and is tested
without a display.
"""
```

`src/mcp_coder/hub/ui/__init__.py`:

```python
"""PySide6 front-end of the hub: renders snapshots and sends actions.

The only package that may import `PySide6`. Decides nothing; decisions live
in `hub.core`.
"""
```

## HOW — `.importlinter`

1. **`layered_architecture`**: replace the top row `mcp_coder.cli | mcp_coder.icoder` with
   `mcp_coder.cli | mcp_coder.icoder | mcp_coder.hub`.
   Insert this one comment line directly above `ignore_imports =` in that contract:

   ```ini
   # H1b adds `mcp_coder.cli.commands.hub -> mcp_coder.hub.**` with the first import.
   ```

2. **New contract after `layered_architecture`** (before the "External Service Integrations Independence" block):

   ```ini
   # -----------------------------------------------------------------------------
   # Contract: No argparse in Logic
   # -----------------------------------------------------------------------------
   # Argument parsing stays in cli; execute_* passes plain values down (D-24,
   # cli/commands/implement.py). Indirect and TYPE_CHECKING imports count.
   # -----------------------------------------------------------------------------
   [importlinter:contract:argparse_free_logic]
   name = No argparse in Logic
   type = forbidden
   source_modules =
       mcp_coder.workflows
       mcp_coder.hub
   forbidden_modules =
       argparse
   ```

3. **`toolkits_isolation`**: add `mcp_coder.hub` to `source_modules`, directly after `mcp_coder.icoder`.

4. **New contracts directly after `textual_library_isolation`** (one shared comment header for both):

   ```ini
   # -----------------------------------------------------------------------------
   # Contracts: PySide6 Library Isolation, Hub Core UI-Free
   # -----------------------------------------------------------------------------
   # PySide6 (`hub` extra) only in hub.ui; H1b adds the ignore line(s) (`hub.ui.**`
   # misses `hub.ui` itself) with the first import. hub.core stays UI-free so a
   # Textual hub.tui can share it; partly redundant if textual isolation widens.
   # -----------------------------------------------------------------------------
   [importlinter:contract:pyside6_library_isolation]
   name = PySide6 Library Isolation
   type = forbidden
   source_modules =
       mcp_coder
   forbidden_modules =
       PySide6

   [importlinter:contract:hub_core_ui_free]
   name = Hub Core UI-Free
   type = forbidden
   source_modules =
       mcp_coder.hub.core
   forbidden_modules =
       PySide6
       textual
       mcp_coder.hub.ui
       mcp_coder.cli
   ```

5. **`test_module_independence`**: add `tests.hub` to `modules`, directly after `tests.icoder`.

## HOW — `tach.toml`

1. New module directly after the `mcp_coder.icoder` module:

   ```toml
   [[modules]]
   path = "mcp_coder.hub"
   layer = "presentation"
   # Hub window behind `mcp-coder hub`. Sibling of cli and icoder; never imports
   # cli. Lower-layer entries document docs/hub/architecture.md §2: tach lets a
   # module import any lower layer and enforces only the same-layer rule.
   depends_on = [
       { path = "mcp_coder.workflows" },
       { path = "mcp_coder.workflow_steps" },       # Auto-merge step
       { path = "mcp_coder.workflow_utils" },
       { path = "mcp_coder.jenkins_operations" },
       { path = "mcp_coder.mcp_workspace_github" },
       { path = "mcp_coder.mcp_workspace" },        # Shared file lock
       { path = "mcp_coder.utils" },
       { path = "mcp_coder.config" },
       { path = "mcp_coder.constants" },
   ]
   ```

2. `mcp_coder.cli` `depends_on`: add `{ path = "mcp_coder.hub" },  # Hub window launcher` after the `mcp_coder.icoder` entry.
3. `mcp_coder.workflows` `depends_on`: add
   `{ path = "mcp_coder.jenkins_operations" },  # Coordinator dispatch` and
   `{ path = "mcp_coder.mcp_workspace" },  # Shared file lock (dispatch lock)`.
4. `tests` `depends_on`: add `{ path = "mcp_coder.hub" },` after `mcp_coder.icoder`.

## HOW — docs

- `docs/architecture/architecture.md` §5:
  - Mermaid box: `A["<b>Entry points</b><br/>cli, icoder"]` → `A["<b>Entry points</b><br/>cli, icoder, hub"]`.
  - New table row after `icoder`:
    `| `hub` | PySide6 window over all active issues. `hub.core` is UI-free (engine, extension points); `hub.ui` is the only `PySide6` importer. Never imports `cli`. |`
- `docs/architecture/enforcement.md`:
  - End of "Layers": `` `workflows` and `hub` never import `argparse` (`argparse_free_logic`); `cli` commands stay thin and pass plain values down, as `cli/commands/implement.py` does. ``
  - End of "Third-party wrappers": `` UI libraries live in one package each (`textual` in `icoder.ui`, `PySide6` in `hub.ui`); `hub.core` is pinned UI-free by its own contract (`hub_core_ui_free`). ``

## ALGORITHM — verification (the "tests" of this step)

```
create packages; edit .importlinter, tach.toml, docs
run lint-imports + tach  -> both pass       (else: one line to pr_info/.blocked.txt, stop)
for each row in the probe table:
    apply the temporary edit; run lint-imports (+ tach where listed)
    assert every listed contract / check fails  (else: one line to pr_info/.blocked.txt, stop)
    revert the edit; confirm the file matches the step's version:
        new (untracked) file, e.g. hub/core/__init__.py -> read_file, compare with its docstring in WHAT
        tracked file (workflows/__init__.py, cli/utils.py) -> git diff shows no change
```

Probe table — apply one row at a time, revert before the next. Never commit a probe.

| Temporary edit | Must break |
|---|---|
| `import PySide6` in `hub/core/__init__.py` | `pyside6_library_isolation`, `hub_core_ui_free` |
| `import textual` in `hub/core/__init__.py` | `textual_library_isolation`, `hub_core_ui_free` |
| `from mcp_coder.hub import ui` in `hub/core/__init__.py` | `hub_core_ui_free` |
| `from mcp_coder import cli` in `hub/core/__init__.py` | `hub_core_ui_free`, `layered_architecture`, `tach check` |
| `import argparse` in `hub/core/__init__.py`, then (separately) in `src/mcp_coder/workflows/__init__.py` | `argparse_free_logic` (both times) |
| `from mcp_coder.jenkins_tools import watch_issues` in `hub/core/__init__.py` | `argparse_free_logic` (chain `watch_issues → watch_since → watch_output → argparse`) |
| `from mcp_coder import hub` in `src/mcp_coder/cli/utils.py` | `layered_architecture` |
| `from mcp_coder import icoder` in `hub/core/__init__.py` | `layered_architecture`, `tach check` |

Tools: `mcp__mcp-tools-py__run_lint_imports_check`, `mcp__mcp-tools-py__run_tach_check`. Edit and revert with `mcp__mcp-workspace__edit_file`. Check the revert of a new file with `mcp__mcp-workspace__read_file` (`git diff` shows nothing for untracked files); check a tracked file with `mcp__mcp-workspace__git` (`diff`).

## DATA

No runtime data. Result: three docstring-only packages, one empty test package, three new import-linter contracts, one new tach module.

## Checks before the commit

1. `git status`/`git diff`: outside `pr_info/`, only the eight files in WHERE changed (changes to `pr_info/TASK_TRACKER.md` and `pr_info/.commit_message.txt` are expected); no probe import left (read the four new files with `read_file`: docstring only / empty).
2. `mcp__mcp-tools-py__run_lint_imports_check`, `mcp__mcp-tools-py__run_tach_check` pass.
   `mcp__mcp-workspace__check_file_size(max_lines=750)` passes: `.importlinter` is 704 lines before the step and the step adds 44 (≈748). Don't lengthen the comment blocks above; if it still exceeds 750, shorten comments rather than allowlisting.
3. `mcp__mcp-tools-py__run_pylint_check`, `mcp__mcp-tools-py__run_mypy_check`, `mcp__mcp-tools-py__run_vulture_check`, `mcp__mcp-tools-py__run_deptry_check`, `mcp__mcp-tools-py__run_ruff_check` pass.
4. `mcp__mcp-tools-py__run_pytest_check` with `extra_args=["-n", "auto", "-m", "not git_integration and not claude_cli_integration and not copilot_cli_integration and not install_integration and not jenkins_integration and not langchain_integration and not llm_integration and not setup_integration and not textual_integration"]` passes.
5. `mcp__mcp-tools-py__run_format_code`, then write the commit message
   `chore(architecture): add hub packages and import rules (#1562)` to `pr_info/.commit_message.txt`.
   Do not commit; the implement workflow commits.
