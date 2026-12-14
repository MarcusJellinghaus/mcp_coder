# Summary — #1845 Package docstrings state responsibility; `__init__.py` holds no logic

Paths are relative to `src/mcp_coder/` unless they start with a top-level folder.

## Goal

Package `__init__.py` files become the single place that states what a package is
for and what does **not** belong there. This is the input for the architecture
review in #1844. Two rules are enforced by a new test:

1. **Content rule** for every `src/**/__init__.py`: only the docstring, imports,
   `__all__`/module-level (annotated) assignments, and `if TYPE_CHECKING:` blocks
   without `else`. No `def`, `class`, `try` or other control flow.
   Per-file, per-statement-type exceptions:
   - `mcp_coder/__init__.py` → `try` (dependency guard + `__version__` fallback)
   - `workflow_utils/__init__.py` → `def __getattr__` only (PEP 562)
2. **Docstring format** for every `tach.toml` module that is a package
   (excluding the root `mcp_coder` and `tests`), i.e. 16 packages:

   ```
   """<One-line summary>.

   Responsibility:
       What the package owns, in 2–5 lines.

   Not here:
       - <thing that looks like it belongs> → `<package that owns it>`
   """
   ```

## Architectural / design changes

| Change | Before | After |
|--------|--------|-------|
| `install()` and its `logger` | defined in `install/__init__.py` | `install/_runner.py` (next to `_env.py`, `_phases.py`); `__init__.py` is a facade exporting `InstallConfig`, `install` |
| `install/project_setup.py` imports | `from . import InstallConfig, install` (through own facade) | `from ._env import InstallConfig`, `from ._runner import install` |
| `DockSpec`, `UiExtension` dataclasses | defined in `hub/ui/extensions/__init__.py` | `hub/ui/extensions/specs.py`; `__init__.py` imports them for its registries and `__all__` |
| vscodeclaude decision matrix, scenarios, state transitions | 246-line docstring of `workflows/vscodeclaude/__init__.py` | new section in `docs/coordinator-vscodeclaude.md`; package docstring ≤ ~15 lines with a link |
| Package responsibility | free-form, mostly one-liners | `Responsibility:` / `Not here:` sections in 16 package docstrings |
| Enforcement | none | `tests/test_package_structure.py` (AST checker + `tomllib` read of `tach.toml`) |
| Architecture-maintenance doc | — | "Lives in" row: package responsibility → package docstring |

Unchanged on purpose:
- Registries stay in `__init__.py` (`hub/core/{actions,assess,columns,cycles,footer,rows,sources}`,
  `hub/ui/extensions`); they are module-level assignments, allowed by rule 1.
- Callers keep importing `install`, `InstallConfig`, `DockSpec`, `UiExtension` from the
  package facade.
- No dependency lists in docstrings: allowed imports live in `tach.toml` / `.importlinter`.
- The 7 single-file `tach.toml` modules are out of scope.

Behavioural consequence: `mcp_coder.install` no longer exposes `run`,
`ensure_system_uv` or `phase_*`. Stale `patch("mcp_coder.install.<name>")` targets now
raise `AttributeError` instead of silently patching nothing. Logger name becomes
`mcp_coder.install._runner` (still captured by `caplog` fixtures on `mcp_coder.install`).

## Files created / modified

Created:
- `src/mcp_coder/install/_runner.py`
- `src/mcp_coder/hub/ui/extensions/specs.py`
- `tests/test_package_structure.py`

Modified — source:
- `src/mcp_coder/install/__init__.py`
- `src/mcp_coder/install/project_setup.py`
- `src/mcp_coder/hub/ui/extensions/__init__.py`
- `src/mcp_coder/workflows/vscodeclaude/__init__.py` (docstring only)
- package docstrings (docstring only, plus one stale comment in `config`):
  `checks`, `cli`, `config`, `hub`, `icoder`, `install`, `jenkins_operations`,
  `jenkins_tools`, `llm`, `prompts`, `services`, `toolkits`, `utils`,
  `workflow_steps`, `workflow_utils`, `workflows` (each `<pkg>/__init__.py`)

Modified — tests (patch target strings only):
- `tests/install/test_install_phases.py`
- `tests/install/test_install_post_checks.py`
- `tests/cli/commands/test_install.py`

Modified — docs:
- `docs/coordinator-vscodeclaude.md`
- `docs/architecture/architecture-maintenance.md`

## Steps

1. [step_1.md](step_1.md) — move `install()` to `install/_runner.py`
2. [step_2.md](step_2.md) — move `DockSpec` / `UiExtension` to `hub/ui/extensions/specs.py`
3. [step_3.md](step_3.md) — test: `__init__.py` content rule
4. [step_4.md](step_4.md) — move the vscodeclaude docstring into `docs/coordinator-vscodeclaude.md`
5. [step_5.md](step_5.md) — test + rewrite: package docstring format for the 16 packages, doc row

Each step is one commit and leaves the test suite green.
