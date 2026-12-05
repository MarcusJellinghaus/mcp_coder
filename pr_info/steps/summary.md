# Summary — Architecture rules for the hub from day one (#1562)

Epic #1561, step G0. Design: `docs/hub/architecture.md` §2 ("Added by G0").

## Goal

Before any hub code exists, `lint-imports` and `tach check` already know `mcp_coder.hub`:

- Qt (`PySide6`) only in `hub.ui`.
- `hub.core` stays UI-free (no `PySide6`, no `textual`, no `hub.ui`, no `cli`).
- The hub never imports `cli`; `cli`, `icoder` and `hub` are independent siblings.
- `workflows` and `hub` never import `argparse`, directly or indirectly (thin CLI, D-24 / D-25).

Every later hub step (#1563, #1569, #1571, …) is checked from its first commit.

## Architectural / design changes

| Area | Change |
|---|---|
| Package layout | New presentation package `mcp_coder.hub` with sub-packages `hub.core` (engine, Qt-free) and `hub.ui` (PySide6 front-end). Docstring-only for now. New test package `tests.hub`. |
| import-linter layers | Top row becomes `mcp_coder.cli \| mcp_coder.icoder \| mcp_coder.hub` — three independent siblings. |
| New contract `hub_core_ui_free` | `mcp_coder.hub.core` must not import `PySide6`, `textual`, `mcp_coder.hub.ui`, `mcp_coder.cli`. |
| New contract `pyside6_library_isolation` | `mcp_coder` must not import `PySide6` (same pattern as `textual_library_isolation`). No `ignore_imports` yet — H1b (#1571) adds the `hub.ui` ignore lines with the first real import. |
| New contract `argparse_free_logic` | `mcp_coder.workflows`, `mcp_coder.hub` must not import `argparse`. Indirect and `TYPE_CHECKING` imports count, so the hub can't import `argparse`-reaching `jenkins_tools` modules. Passes on `main` today. |
| Existing contracts | `toolkits_isolation` gains `mcp_coder.hub`; `test_module_independence` gains `tests.hub`. |
| tach | New module `mcp_coder.hub` (layer `presentation`). `cli` and `tests` may depend on it. `workflows` gains `jenkins_operations` and `mcp_workspace` (documentation for #1563 / G6; tach enforces only same-layer imports). |
| Docs | `docs/architecture/architecture.md` §5 lists `hub` as an entry point; `docs/architecture/enforcement.md` gets one sentence on UI-library isolation and one on `argparse`-free logic. |

Why empty packages instead of optional layers: forbidden and independence contracts reject modules that don't exist and have no optional form. Why no `ignore_imports` for the hub yet: an ignore line that matches no import fails its contract.

## Files

Created:

- `src/mcp_coder/hub/__init__.py`
- `src/mcp_coder/hub/core/__init__.py`
- `src/mcp_coder/hub/ui/__init__.py`
- `tests/hub/__init__.py`

Modified:

- `.importlinter`
- `tach.toml`
- `docs/architecture/architecture.md`
- `docs/architecture/enforcement.md`

Unchanged on purpose: `pyproject.toml` (extra, markers belong to #1569 / #1571), `vulture_whitelist.py`, `[tool.deptry]`.

## Testing approach

No production code, so no pytest tests. The "tests" are the contracts themselves: the step adds the rules, checks they pass on the clean tree, then proves each one fires with temporary probe imports (reverted, never committed).

## Steps

1. [step_1.md](step_1.md) — hub packages, import-linter / tach rules, docs, contract probes.
