# review-plan review log 1

## Round 1 — 2026-12-13

**Findings**:

`pr_info/steps/step_1.md:10` — high — Step 1 only adds the `S99F` constant to `next_action_rows.py`, but that file's `_catalogue()` (built on `tests/hub/catalogue_config.py`) has no `merge_failed` workflow label. A `status-99f:merge-failed` row then resolves to no status and returns `fix status labels`, so every planned 99f test fails. The step must also add a `merge_failed` entry to `_catalogue()`: `name=S99F`, category `human_action`, `failure: True`, `attention: "dark_red"` (the `DARK_RED` assertion depends on it), and the session/vscodeclaude settings the fall-through test needs.
`pr_info/steps/step_5.md:36` — medium — The plan puts `import winreg` inside the function body. Ruff selects `PLC0415` for `src/`, and none of the allowed noqa reasons (optional extra, provider loading, import cycle, startup) fits a Windows-only stdlib module, so the ruff check fails. Use a module-level `if sys.platform == "win32": import winreg` and keep the positive guard inside the function.
`pr_info/steps/step_2.md:7` — medium — Step 2 is one commit touching about 13 source files, about 20 test files and 6 docs. It can be split into two steps that each leave the code working: (a) remove the UI path (`CellDelegate` button / `editorEvent` / `inline_clicked`, `INLINE_ACTION_ROLE`, `HubTreeModel(actions=…)`, `_on_inline`, `test_merge_ui.py`); (b) remove the core path (`Action.inline`, `inline_action()`, `make_finisher` params, `Registries.actions`, `RowView.inline_action`, builders, docs). The rule to remove `RowView.inline_action` everywhere at once still holds inside (b).
`pr_info/steps/step_2.md:57` — low — `test_next_action_cell_has_no_button` checks only that attributes are missing (`not hasattr(window._delegate, "inline_clicked")`). That tests the implementation, not behaviour. A better check: the Next Action cell paints or answers like a plain cell, e.g. no extra role data, and a left click on the cell triggers no runner call.
`pr_info/steps/step_6.md:14` — low — Step 6 only changes one argument (the notification title) plus test expectations. It is tiny and part of the same "app identity" theme, so merge it into step 5.

**Decisions**:

tasks

- In pr_info/steps/step_1.md, extend the step so it also adds a `merge_failed` workflow-label entry to `_catalogue()` in `next_action_rows.py` (built on `tests/hub/catalogue_config.py`). Set `name=S99F`, category `human_action`, `failure: True` and `attention: "dark_red"`, plus the session/vscodeclaude settings the fall-through test needs. Without this entry, a `status-99f:merge-failed` row returns `fix status labels` and every planned 99f test fails, including the `DARK_RED` assertion.
- In pr_info/steps/step_5.md, replace the in-function `import winreg` with a module-level `if sys.platform == "win32": import winreg` and keep the positive platform guard inside the function. This keeps ruff's PLC0415 check (selected for `src/`) passing without a noqa.

**Changes**:

applied
applied
applied
