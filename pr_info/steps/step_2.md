# Step 2 — Move the typed label model into `config` (pure move)

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md`.
> Pure move: follow `.claude/knowledge_base/refactoring_principles.md`. One commit: move, imports, checks green.

## Goal

The typed model moves from `hub/core/labels.py` into `config/label_config.py` unchanged;
the hub and its tests import it from there; `hub/core/labels.py` is deleted. No logic
change: strict validation, caching and read-only mappings land in step 3.

## WHERE

- Source: `src/mcp_coder/hub/core/labels.py` (after step 1 it no longer imports `console_log`).
- Destination: `src/mcp_coder/config/label_config.py`.
- Symbols moved with `move_symbol` (one call, all names): `logger`, `Category`, `_CATEGORIES`,
  `AttentionLevel`, `_logged_attention`, `StatusInfo`, `LabelCatalogue`, `short_name`, `_attention`,
  `_status_info`, `catalogue_from_config`, `load_label_catalogue`.
- `hub/core/labels.py` — **deleted** once empty.
- Importers updated by the tool: `hub/core/{dependency_chart,legend,links,links_work_order,model,publish,settings_ui}.py`,
  `hub/core/actions/dependency_chart.py`, `hub/core/assess/{base,next_action,whose_turn}.py`,
  `hub/core/rows/basic.py`, `hub/core/watch/{base,epic,epic_run,epic_watch,labels,run}.py`,
  `hub/ui/{chart_dialog,legend}.py`; check with a search for `labels import` under `src/mcp_coder/hub`.
- Tests: `tests/hub/core/test_labels.py` → `tests/config/test_label_catalogue.py` (`move_file`), and every
  `mcp_coder.hub.core.labels` import under `tests/` (about 40 files, e.g. `tests/hub/builders.py`,
  `tests/hub/conftest.py`, `tests/hub/core/test_publish*.py`, `tests/hub/core/assess/*`,
  `tests/hub/core/watch/*`, `tests/hub/ui/*`, `tests/workflows/vscodeclaude/test_helpers.py`,
  `test_launch_vscode_env_vars.py`, `test_session_launch.py`).

## WHAT

No new or changed signatures. `Category`, `AttentionLevel`, `StatusInfo`, `LabelCatalogue`,
`catalogue_from_config`, `load_label_catalogue` keep their names, so patch targets like
`monkeypatch.setattr(publish, "load_label_catalogue", ...)` keep working.

## HOW

- `move_symbol` from `hub/core/labels.py` to `config/label_config.py`; it rewrites imports. The moved code's
  own imports of `label_config` helpers become plain module-level references.
- Allowed edits only: imports (`logging`, `dataclasses.field`/`replace`, `typing.Literal`/`cast`,
  `collections.abc`, `mcp_coder.config.workflow_mapping.STEP_OF_LABEL`), renaming `short_name` →
  `_short_name` (it has no caller outside the module), patch-target strings naming
  `mcp_coder.hub.core.labels`, stale names in comments/docstrings.
- `label_config.py` stays a leaf: stdlib plus `config.workflow_mapping`. Check it stays under 750 lines.
- Move the test file with `move_file`; its module-level markers come along.

## ALGORITHM

none (move only).

## DATA

unchanged.

## TESTS

- `tests/config/test_label_catalogue.py` (moved from `tests/hub/core/test_labels.py`): imports from
  `mcp_coder.config.label_config`; same tests, same count, same markers.
- Every test importing or patching `mcp_coder.hub.core.labels` now names `mcp_coder.config.label_config`;
  string patch targets (`"mcp_coder.hub.core.labels.<name>"`) are listed by `move_symbol` and fixed by hand.
- Verify the move: test count unchanged, no patch target that resolves but patches nothing.
- Slow / integration tests: none.
