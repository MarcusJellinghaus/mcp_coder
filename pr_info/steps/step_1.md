# Step 1 — Rename "Also show labels…" to "Label groups…"

## LLM prompt
Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_1.md`) only.
Rename the user-visible name of the View menu entry and its dialog; ids and keys stay. Tests first, then code
and docs. One commit.

## WHERE
- `src/mcp_coder/hub/core/ui_registry.py` — `MENU_ENTRIES` entry `("View", "extra_labels", …, 45, "extra_labels_dialog")`.
- `src/mcp_coder/hub/core/actions/extra_labels.py` — module docstring (line 1), class / function docstrings (lines ~25, ~50), `label="Also show labels…"` (line ~69).
- `src/mcp_coder/hub/ui/extra_labels_dialog.py` — module docstring, `_TITLE`.
- `src/mcp_coder/hub/core/labels.py` — `non_status_labels` docstring ("the Also show labels… checklist").
- `src/mcp_coder/hub/core/rows/extra_labels.py` — module docstring ("View → Also show labels…").
- Tests: `tests/hub/core/test_ui_registry.py` (line ~83), `tests/hub/core/actions/test_extra_labels.py` (lines 1, ~52), `tests/hub/ui/test_extra_labels_dialog.py` (lines 1, ~112, ~227).
- Docs: `docs/hub/requirements.md` R-111, `docs/hub/data-model.md` (`view.extra_labels` row), `docs/hub/architecture.md` (row selectors paragraph), `docs/hub/data-inventory/hub-memory-and-settings.md` (`view.extra_labels` row), `docs/hub/data-inventory/work-groups.md` (Label: X groups row).

## WHAT
- Menu entry text: `"Label groups…"`.
- `Action.label`: `"Label groups…"`.
- `_TITLE = "Label groups"` (no ellipsis).
- Every docstring / doc mention of "Also show labels…" → "Label groups…" (R-111 heading "Label groups").

## HOW
- Text-only change. Keep the ids `extra_labels`, `extra_labels_dialog`, the setting `view.extra_labels`, the class `ExtraLabelsDialog` and the group label `Label: <name>` unchanged.
- After the change, a project search for `Also show labels` must find nothing.

## TDD
1. Update the three test files to expect the new texts (`"Label groups…"` in the registry / action tests and in the View-menu lookup; window title `"Label groups"`).
2. Run them — they fail.
3. Change the source and docs; tests pass.

## DATA
No data structures change.
