<!--
title: Architecture rules for the hub from day one
repo: MarcusJellinghaus/mcp_coder
labels: [Coding Standard, refactor]
step: G0
depends_on: []
blocks: [G1, H1a]
-->

**Blocked by** nothing. Part of epic {{EPIC}} (step G0).

## Purpose

The hub adds a third presentation package and a second UI library. If the rules arrive with the first hub code ({{H1a}}), that code is written before anything checks it. After this issue `lint-imports` and `tach check` already know `mcp_coder.hub`: Qt stays in `hub.ui`, `hub.core` stays UI-free, the hub never imports `cli`, `workflows` and the hub never import `argparse` (thin CLI, D-24), and `workflows` may use `jenkins_operations`. Every later step is checked from its first commit.

## Feasibility (checked in the installed tools)

- **import-linter, layers:** a listed layer that doesn't exist raises `Missing layer …: module … does not exist`, unless it is wrapped in parentheses (optional layer) — `importlinter/contracts/layers.py`.
- **import-linter, forbidden / independence:** every source module and every *internal* forbidden module must exist (`_check_all_modules_exist_in_graph` → `Module '…' does not exist.`). *External* forbidden modules not in the graph are skipped (`forbidden_modules_in_graph`); they must be top-level names and need `include_external_packages = True` (already set). So `PySide6` can be forbidden before it is installed or imported. `argparse` gets the same handling (stdlib counts as external; precedent: `subprocess_isolation` forbids `subprocess`). Unlike `PySide6` it is already in the graph — imported by `cli`, `install`, `jenkins_tools` — so its contract is checked from G0 on, not skipped.
- **import-linter, `ignore_imports`:** an expression that matches no import fails the contract (`unmatched_ignore_imports_alerting` defaults to `error`, `contract_utils.remove_ignored_imports_and_report`). Ignore lines for imports that don't exist yet can't land in G0.
- **tach:** the check runs in the compiled Rust extension; the Python package doesn't show how a `[[modules]]` path without files is treated. Moot, because G0 creates the packages; the PR's `tach check` confirms.

Consequence: G0 creates the empty packages. `workflows/coordinator/` is not created: no contract names it, both tools count it as part of `mcp_coder.workflows`, and {{G1}} creates it with its content.

## Scope

**Packages** (docstring only, stating role and rule; nothing else):
- `src/mcp_coder/hub/__init__.py` — hub window behind `mcp-coder hub`; presentation, sibling of `cli` and `icoder`; never imports `cli`.
- `src/mcp_coder/hub/core/__init__.py` — engine, sources, cycles, snapshot, assessment, actions; no Qt, no Textual, no `hub.ui`; every decision lives here and is tested without a display.
- `src/mcp_coder/hub/ui/__init__.py` — PySide6 front-end; the only package that may import `PySide6`; renders snapshots, sends actions, decides nothing.
- `tests/hub/__init__.py` — empty, like the other test packages.

**`.importlinter`:**
- `layered_architecture`: top row `mcp_coder.cli | mcp_coder.icoder | mcp_coder.hub`. `|` makes the three independent, so the hub can't import `cli` and `cli` can't import the hub except through an ignore line.
- New `hub_core_ui_free` (forbidden): `mcp_coder.hub.core` → `PySide6`, `textual`, `mcp_coder.hub.ui`, `mcp_coder.cli`. Partly redundant with the library contracts and the layers; it pins the intent where a later Textual UI (`hub.tui`) would widen `textual_library_isolation`.
- New `pyside6_library_isolation` (forbidden, same pattern as `textual_library_isolation`): `mcp_coder` → `PySide6`, no `ignore_imports` yet; comment: H1b adds `mcp_coder.hub.ui.** -> PySide6` with the first import.
- Comment above the layers contract's `ignore_imports`: H1b adds `mcp_coder.cli.commands.hub -> mcp_coder.hub.ui` with the import (function-local, `# noqa: PLC0415  # optional extra`, as in `cli/main.py`).
- New `argparse_free_logic` (forbidden, D-25): `mcp_coder.workflows`, `mcp_coder.hub` → `argparse`, no `ignore_imports`. Comment: argument parsing stays in `cli`; each `execute_*` resolves args to plain values and makes one call below `cli` (D-24, `cli/commands/implement.py`). Passes today: nothing under `workflows/` imports `argparse`; `cli`, `install`, `jenkins_tools` are not covered. Indirect imports count (`allow_indirect_imports` defaults to false): the hub must not import `jenkins_tools.watch_issues` / `watch_since` / `watch_output` / `watch_cli`, which reach `argparse`; {{G5}} moves the helpers the hub needs into `jenkins_operations`.
- `toolkits_isolation`: add `mcp_coder.hub` to `source_modules`. `test_module_independence`: add `tests.hub`.

**`tach.toml`:**
- `[[modules]] mcp_coder.hub`, layer `presentation`, `depends_on`: `workflows`, `workflow_steps` (merge), `workflow_utils`, `jenkins_operations` (not `jenkins_tools`: G5 moves what the hub needs down, and its watch modules reach `argparse`), `mcp_workspace_github`, `mcp_workspace` (MW2's `file_lock`, D-29), `utils`, `config`, `constants` (the arrows of architecture §2).
- `mcp_coder.cli` and `tests` gain `{ path = "mcp_coder.hub" }`.
- `mcp_coder.workflows` gains `{ path = "mcp_coder.jenkins_operations" }` (taken over from {{G1}}: the coordinator's `core.py` uses `JenkinsClient`, `job_url_path`, `build_jenkins_label`, `find_waiting_build`) and `{ path = "mcp_coder.mcp_workspace" }` (G6's dispatch lock through MW2's `file_lock`).

**Unchanged:** `pyproject.toml` (the `hub` extra, `pytest-qt` and the `hub_ui_integration` marker are {{H1b}}'s, the `hub_probe_integration` marker {{H1a}}'s), `vulture_whitelist.py` (docstring-only packages), `[tool.deptry]` (nothing imports `PySide6` yet).

**Docs:**
- `docs/architecture/architecture.md` §5: entry-points box becomes "cli, icoder, hub"; new table row `hub`: PySide6 window over all active issues; `hub.core` is UI-free (engine, extension points), `hub.ui` the only `PySide6` importer; never imports `cli`.
- `docs/architecture/enforcement.md`, "Third-party wrappers": one sentence — UI libraries live in one package each (`textual` in `icoder.ui`, `PySide6` in `hub.ui`); `hub.core` is pinned UI-free by its own contract. One more: `workflows` and `hub` never import `argparse`; `cli` commands stay thin (implement pattern).
- `docs/hub/architecture.md` §2 already lists the rules as added by G0.

**Proof the contracts fire** (scratch, not committed): on a throwaway branch add one import at a time to `hub/core/__init__.py` — `import PySide6`, `import textual`, `from mcp_coder.hub import ui`, `from mcp_coder import cli`, `import argparse` — plus `import argparse` to a `workflows` module, `from mcp_coder.jenkins_tools import watch_issues` to `hub/core/__init__.py` (indirect chain `watch_issues → watch_since → watch_output → argparse`), and `from mcp_coder import hub` to a `cli` module; run `lint-imports`; each must fail naming the contract. `tach check` should also fail for the hub → `cli` import and a hub → `icoder` import (neither is in the hub's `depends_on`); if tach lets a same-layer import through, say so in the PR — the layers contract still catches both. Paste the result lines into the PR description.

## Requirements covered

- N-03 — the UI-free core is enforced, not just intended; a Textual UI over the same core stays possible.
- N-04 (prerequisite) — `PySide6` confined to `hub.ui`, so the CLI install stays light.

## Out of scope

- Any hub code → {{H1a}}; the `hub` extra and the two `ignore_imports` lines that need real imports → {{H1b}}.
- Moving coordinator code into `workflows/coordinator` → {{G1}}.

## Acceptance criteria

- [ ] `lint-imports` and `tach check` pass on `main` + G0, with the three hub packages and `tests/hub/` present.
- [ ] The scratch violations above each break the expected contract (listed in the PR).
- [ ] Each new package's docstring states its role and its import rule.
- [ ] `tach.toml` lets `mcp_coder.workflows` depend on `mcp_coder.jenkins_operations`.
- [ ] `argparse_free_logic` is active on `main` + G0: an `argparse` import in `workflows` or `hub`, direct or through `jenkins_tools.watch_issues`, fails it; `cli`, `install`, `jenkins_tools` are unaffected.
- [ ] pylint, mypy, pytest, vulture, deptry pass.

## Decisions

- D-90 (PySide6, UI-free core), D-91 (hub never imports `cli`), D-24 (thin CLI), D-25 (`argparse` contract: makes "no workflow function takes an `argparse.Namespace`" from {{G1}} / {{G2}} permanent).
- Empty packages instead of optional `(mcp_coder.hub)` layers: forbidden and independence contracts have no optional form (Feasibility).

## Dependencies / references

- Read first: docs/hub/architecture.md (§2 Where things go), docs/architecture/architecture.md (§5), docs/architecture/enforcement.md, `.importlinter`, `tach.toml`.
- Epic {{EPIC}}; depends on nothing; blocks {{G1}} (tach line), {{H1a}} (packages and contracts).
