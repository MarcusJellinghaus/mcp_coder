# Step 1 — Hub packages, architecture rules, docs

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md` exactly.
> Create the four package files, edit `.importlinter`, `tach.toml` and the two docs,
> run the contract probes in the verification table (temporary edits, each reverted),
> then run all checks. One commit at the end. Do not edit `pr_info/TASK_TRACKER.md`.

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
   Insert these comment lines directly above `ignore_imports =` in that contract:

   ```ini
   # H1b (hub window) adds `mcp_coder.cli.commands.hub -> mcp_coder.hub.**`
   # with the first import: execute_hub builds HubOptions from hub.core and
   # calls hub.ui.run_hub, the hub.ui import function-local
   # (`# noqa: PLC0415  # optional extra`). Not earlier: an ignore line that
   # matches no import fails the contract.
   ```

2. **New contract after `layered_architecture`** (before the "External Service Integrations Independence" block):

   ```ini
   # -----------------------------------------------------------------------------
   # Contract: No argparse in Logic
   # -----------------------------------------------------------------------------
   # Argument parsing stays in cli. Each cli execute_* resolves args to plain
   # values and makes one call below cli (thin CLI, D-24; see
   # cli/commands/implement.py). Indirect imports and `if TYPE_CHECKING:`
   # imports count (tach ignores the latter, so only this contract catches
   # them). Most jenkins_tools modules reach argparse, so workflows and hub
   # can't import them. cli, install and jenkins_tools are not covered.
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

4. **New contracts directly after `textual_library_isolation`**:

   ```ini
   # -----------------------------------------------------------------------------
   # Contract: PySide6 Library Isolation
   # -----------------------------------------------------------------------------
   # PySide6 (optional `hub` extra) may be imported only by hub.ui, so the CLI
   # install stays light. No ignore_imports yet: an ignore line that matches no
   # import fails the contract. H1b (hub window) adds the line(s) for PySide6
   # imports in mcp_coder.hub.ui and below with the first import
   # (`mcp_coder.hub.ui.**` does not match the package itself).
   # -----------------------------------------------------------------------------
   [importlinter:contract:pyside6_library_isolation]
   name = PySide6 Library Isolation
   type = forbidden
   source_modules =
       mcp_coder
   forbidden_modules =
       PySide6

   # -----------------------------------------------------------------------------
   # Contract: Hub Core UI-Free
   # -----------------------------------------------------------------------------
   # hub.core holds every hub decision and is tested without a display, so
   # another front-end (e.g. a Textual hub.tui) can run on the same core.
   # Partly redundant with the library contracts and the layers; it keeps the
   # rule when textual_library_isolation is widened for such a front-end.
   # -----------------------------------------------------------------------------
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
    revert the edit; confirm with git diff that the file matches the step's version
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

Tools: `mcp__mcp-tools-py__run_lint_imports_check`, `mcp__mcp-tools-py__run_tach_check`. Edit and revert with `mcp__mcp-workspace__edit_file`; check with `mcp__mcp-workspace__git` (`diff`).

## DATA

No runtime data. Result: three docstring-only packages, one empty test package, three new import-linter contracts, one new tach module.

## Checks before the commit

1. `git status`/`git diff`: only the eight files in WHERE changed; no probe import left.
2. `mcp__mcp-tools-py__run_lint_imports_check`, `mcp__mcp-tools-py__run_tach_check` pass.
3. `mcp__mcp-tools-py__run_pylint_check`, `mcp__mcp-tools-py__run_mypy_check`, `mcp__mcp-tools-py__run_vulture_check`, `mcp__mcp-tools-py__run_deptry_check`, `mcp__mcp-tools-py__run_ruff_check` pass.
4. `mcp__mcp-tools-py__run_pytest_check` with `extra_args=["-n", "auto", "-m", "not git_integration and not claude_cli_integration and not copilot_cli_integration and not install_integration and not jenkins_integration and not langchain_integration and not llm_integration and not setup_integration and not textual_integration"]` passes.
5. `mcp__mcp-tools-py__run_format_code`, then commit the eight files:
   `chore(architecture): add hub packages and import rules (#1562)`.
