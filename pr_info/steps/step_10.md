# Step 10 — iCoder branch info bar on the model

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_10.md`.
> Write the tests first, then the code. One commit: tests, implementation, checks green.

## Goal

The iCoder branch info bar takes its workflow-label colours from the model.

## WHERE

- `icoder/ui/widgets/branch_info_bar.py` — `on_mount` (lines ~107-118), imports (~23-26), module docstring
  ("`labels.json` is loaded once at mount time" → "label colours come from the label catalogue").

## WHAT

`BranchInfoBar.on_mount(self) -> None` — unchanged signature.

## HOW

- `from mcp_coder.config.label_config import load_label_catalogue`.
- Inside the existing broad `try`:
  `self._label_colors = {info.name: info.color for info in load_label_catalogue().statuses.values()}`.
- The `"name" in lbl and "color" in lbl` filter goes (validation guarantees both). A broken file now
  gives no colours at all instead of skipping the bad entry (accepted).

## ALGORITHM

none.

## DATA

`self._label_colors: dict[str, str]` — name → hex colour, as today.

## TESTS

- `tests/icoder/test_branch_info_bar.py`: patches of `load_labels_config` / `get_labels_config_path`
  become `branch_info_bar.load_label_catalogue` (returning `catalogue_from_config(minimal_labels_config())`,
  or raising `ValueError` for the empty-colours case). Drop the "entry without color is skipped" case.
- Slow / integration tests: `textual_integration` tests in that file, if any, run locally (no external service).
