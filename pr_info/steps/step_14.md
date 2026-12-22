# Step 14 — Docs name the model, not the old helpers

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_14.md`.
> Docs only; one commit, checks green.

## Goal

Docs describe `config/label_config.py` as the one place that reads `labels.json`, the
once-per-process load, and the strict validation. No doc names a deleted helper or
`hub/core/labels.py`.

## WHERE

- `src/mcp_coder/config/labels_schema.md`:
  - `vscodeclaude` table: add `requires_branch` (bool, no) and `color` (string, no — validated, not read by code);
  - a short "Loading" section: read once per process through `load_label_catalogue()`; a file that breaks any
    rule (missing or mistyped field, unknown category, duplicate name or internal id, …) fails to load as a whole
    with `ValueError`; tests build their own catalogue with `catalogue_from_config`.
- `docs/hub/data-model.md` — replace "re-read on every call" with "loaded once per process"; point to
  `config/label_config.py`.
- `docs/hub/architecture.md`, `docs/hub/watch-contract.md` — new location of `StatusInfo` / `LabelCatalogue`.
- `docs/hub/data-inventory/status-label.md`, `holds.md`, `hub-memory-and-settings.md`, `jenkins.md`,
  `row-view.md` — names and location of the model, `is_status_label` / `status_labels`,
  `ignore_reasons(..., catalogue)`; remove `hub/core/labels.py`, `build_label_lookups`,
  `load_labels_config`, `get_labels_config_path`, `ignore_specs`, `console_log.status_labels`.
- Other hits of a search for those names under `docs/`, `.claude/skills/` and `tools/*.md`
  (e.g. `docs/coordinator-vscodeclaude.md`, `docs/architecture/architecture.md`, `docs/getting-started/label-setup.md`,
  `docs/repository-setup/github.md`, `tools/jenkins_status_check.md`): update only lines that name a deleted helper
  or the old location.

## WHAT / HOW / ALGORITHM / DATA

Text edits only. Keep each doc's existing structure; state what the code does now, not what changed.

## TESTS

- Docs tests that already run in the unit suite (`tests/docs/`) must stay green.
- Slow / integration tests: none.
