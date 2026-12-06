# review-plan review log 1

## Round 1 — 2026-12-06

**Findings**:

pr_info/steps/summary.md:93 — high — The plan runs `UI_ACTIONS` handlers only for `ok=True` results (also `step_10.md:41-43,57-60`). The issue says a handler runs "after the core action finishes" with no `ok` condition. F12 (#1581) needs its Verify action to return `ok` from the exit code and show the full output in a dialog through an H1b `UI_ACTIONS` handler. Under this rule a failed Verify, which is when the output matters most, never opens the dialog. Fix: always call the registered handler with the result, and keep the status-bar message for `ok=False`.

pr_info/steps/step_13.md:38 — high — The repo dialog has no way to send repo actions. `WidgetFactory` gets only `(setting, repo, value, engine, disabled)`, and `open_repo_dialog` gets no window. So a dialog widget can't reach `HubMainWindow.run_action(id, None, repo)`, even though `summary.md:54-58` says it does. The issue requires "repo actions via the repo settings dialog". F12's `button` kind needs this path, so a Verify result can reach the status bar and `UI_ACTIONS` with its `repo` set. Fix: give the dialog and the widget factory a `run_action` callable, and test that a fake repo action sent from the dialog arrives with its `repo`.

pr_info/steps/summary.md:181 — medium — The rule "UI test modules start with … `pytest.importorskip(...)`" leaves out how those tests import the Qt-using `hub.ui` modules. A module-level import after a module-level `importorskip` fails ruff E402: confirmed with a scratch probe, and E402 is selected in `[tool.ruff.lint]`. Fix: add one rule for steps 4–18, e.g. import `hub.ui` Qt modules inside test functions or fixtures (PLC0415 is already ignored for tests).

pr_info/steps/step_13.md:13 — medium — Adding `REPOS` to `ACTIONS` breaks `tests/hub/core/actions/test_refresh.py:42` (`assert ACTIONS == [REFRESH, FULL_REFRESH]`). That test file is not in the WHERE list of step 13, 17 or 18, and steps 17 and 18 add `OPEN_CONFIG` and `RUN_VERIFY` to the same list.

pr_info/steps/step_8.md:36 — medium — The fallback "`select_all()` with `contributors=[]`" removes `assess_row` from the publish timing. The issue requires the scale test to time the whole pipeline (selectors → `assess_row` → highlight → filter → grouper) with the real registries. Fix: build fixture state that the real contributors accept, or stop and report instead of dropping stages.

pr_info/steps/step_2.md:1 — low — Step 2 only edits three lines of docs. The issue puts these doc fixes in step 1, and the planning principles say to merge tiny steps. Fold it into step 1.

pr_info/steps/step_2.md:25 — low — The new data-model text says the inline button comes from `hub/ui/main_window.py`. In this plan, `inline_action` lives in `hub/ui/tree_model.py` and the button is painted in `delegate.py` (step 7), so the doc would point at the wrong module.

pr_info/steps/step_16.md:73 — low — The two-instance test calls `build_engine(..., single_instance=True, …)` but does not say to pass `settings_path=tmp_path / "hub.json"` and `registry_provider=empty_registry`. The first build that succeeds would then open the user's real `hub.json` and use the real `RegistryLoader`. Spell these out as step 15's test does.

**Decisions**:

tasks

- In pr_info/steps/summary.md:93 and pr_info/steps/step_10.md:41-43,57-60, change the rule so the registered UI_ACTIONS handler is always called with the ActionResult, whether ok is True or False. Keep the status-bar message for ok=False. Add a test that a handler receives an ok=False result.
- In pr_info/steps/step_13.md (around line 38), give open_repo_dialog and the WidgetFactory signature a run_action callable that forwards to HubMainWindow.run_action(id, None, repo). Make summary.md:54-58 match. Add a test that a fake repo action sent from the dialog widget reaches run_action with its repo set.
- In pr_info/steps/summary.md near line 181, add a rule for UI test modules in steps 4-18: import the Qt-using hub.ui modules inside test functions or fixtures, after the module-level pytest.importorskip, so ruff E402 does not fire. PLC0415 is already ignored for tests.
- Add tests/hub/core/actions/test_refresh.py to the WHERE list in pr_info/steps/step_13.md. Say how its assertion `ACTIONS == [REFRESH, FULL_REFRESH]` (line 42) changes when REPOS is added. Do the same in step_17.md for OPEN_CONFIG and in step_18.md for RUN_VERIFY. Alternatively, rewrite that assertion once so it checks membership and does not break again.
- In pr_info/steps/step_8.md around line 36, remove the fallback that uses select_all() with contributors=[]. The scale test must time the whole pipeline with the real registries: selectors → assess_row → highlight → filter → grouper. Tell the implementer to build fixture state that the real contributors accept. If that is not possible, the implementer stops and reports instead of dropping stages.
- In pr_info/steps/step_2.md around line 25, correct the data-model doc text. inline_action is defined in hub/ui/tree_model.py and the inline button is painted in hub/ui/delegate.py, not in hub/ui/main_window.py.
- In pr_info/steps/step_16.md around line 73, the two-instance test must pass settings_path=tmp_path / "hub.json" and registry_provider=empty_registry to each build_engine(..., single_instance=True, ...) call, as step 15's test does. This keeps the test from opening the real user hub.json or using the real RegistryLoader.

**Changes**:

applied
applied
applied
applied
applied
applied
applied
applied

## Round 2 — 2026-12-06

**Findings**:

- `pr_info/steps/step_10.md:55` — high — Inline-button clicks go straight to `run_action`, so they skip `_trigger` and its `Action.confirm` dialog. F9 (#1582) registers Merge with `inline=True` and the confirm text "Squash-merge PR #N into <base>?", and expects H1b to ask before merging. It is the only irreversible hub action, and under this plan the inline button merges with no confirmation. Fix: look up the `Action` and `RowView` by the key and call `_trigger(action, row)`, as double-click does. Add a test to the inline-click case at line 81: an inline action with `confirm` and `QMessageBox.question` patched to `No` sends nothing; `Yes` sends it.
- `pr_info/steps/step_13.md:44` — medium — Import cycle. `repo_dialog.py` takes `RunAction` from `hub/ui/extensions/__init__.py` (it is needed at runtime, because the `WidgetFactory` alias is evaluated at module level). Meanwhile `extensions/__init__.py` imports `open_repo_dialog` from `repo_dialog` to register `UI_ACTIONS["repos"]` (line 81). Steps 17 and 18 repeat the same two-way import with `desktop.py` and `text_dialog.py`. Pylint R0401 or a partial-import `ImportError` will fire. Fix: define `RunAction` and `UiActionHandler` in the Qt-free `hub/ui/base.py`, and have both sides import them from there.
- `pr_info/steps/step_12.md:51` — medium — `table_state` saves `tree.columnWidth(i)` for hidden columns too, and Qt returns 0 for a hidden section (analytical, not run). Hide a column, restart, then show it again through the column chooser, and it comes back with width 0. Fix: save `width` only for visible columns, or keep the last known width. Add a test for hide → restart → unhide that checks the width is greater than 0.
- `pr_info/steps/step_7.md:12` — low — Step 7 adds a required `actions` argument to `HubTreeModel.__init__` (line 27). The `HubTreeModel(columns)` calls in the tests from steps 5 and 6 (`tests/hub/ui/test_tree_model.py`, `test_tree_model_roles.py`) then break, and neither file is in step 7's WHERE list. Fix: add both files to WHERE, or give `actions` a default of `()`.
- `pr_info/steps/step_8.md:29` — low — Step 8 says to follow a `_state` helper in `tests/hub/core/test_publish.py`, but there is no such helper. The state builder there is `_view` (it returns a `StateView`); `_inputs` and `_registries` do exist.
- `pr_info/steps/step_3.md:15` — low — The tests for `src/mcp_coder/hub/ui/base.py` go into `tests/hub/ui/test_engine_protocol.py`. The planning principles say test files mirror source modules, so this should be `tests/hub/ui/test_base.py`.

**Decisions**:

tasks

- In pr_info/steps/step_10.md around line 55, route inline-button clicks through `_trigger(action, row)`, the same path double-click uses. Look up the `Action` and `RowView` by key instead of calling `run_action` directly, so `Action.confirm` is honoured. Extend the inline-click test at line 81 with two cases. In both, the inline action has `confirm` set and `QMessageBox.question` is patched. When the patch returns No, nothing is sent. When it returns Yes, the action is sent.
- In pr_info/steps/step_13.md around line 44, define `RunAction` and `UiActionHandler` in the Qt-free `src/mcp_coder/hub/ui/base.py`. Have `repo_dialog.py` and `hub/ui/extensions/__init__.py` both import them from there, which removes the two-way import. Make the same change for `desktop.py` in step_17.md and `text_dialog.py` in step_18.md.
- In pr_info/steps/step_12.md around line 51, make `table_state` save the width only for visible columns, or keep the last known width of a hidden column. Add a test: hide a column, save and restore the state, show the column again, and assert its width is greater than 0.
- In pr_info/steps/step_7.md, keep the existing `HubTreeModel(columns)` calls from steps 5 and 6 working. Either give the new `actions` parameter of `HubTreeModel.__init__` a default of `()`, or add `tests/hub/ui/test_tree_model.py` and `tests/hub/ui/test_tree_model_roles.py` to step 7's WHERE list and update their constructor calls.
- In pr_info/steps/step_8.md around line 29, replace the reference to the nonexistent `_state` helper. Point to the helpers that exist in `tests/hub/core/test_publish.py`: `_view`, which returns a `StateView`, plus `_inputs` and `_registries`.

**Changes**:

applied
applied
applied
applied
applied
applied

## Round 3 — 2026-12-06

**Findings**:

No critical or high findings this round. These two medium findings are all that's left; I changed no files.

pr_info/steps/step_9.md:84 — medium — One acceptance criterion has no test in any step: "The UI stays responsive while a source hangs or fails". Every window test runs over `FakeEngine`, and none runs the window over a real `HubEngine` whose source blocks (`FakeSource` with an unset `gate`) or raises. Nothing checks that the UI thread still processes events and snapshots in that case.

pr_info/steps/step_5.md:94 — medium — The test says a "dimmed" field-only change gives "no structural signal". But `apply_snapshot` calls `_reorder()` on every snapshot (step_5.md:61-65, line 76), so `layoutAboutToBeChanged` and `layoutChanged` fire every time. If the test counts layout signals as structural, it fails against the specified algorithm. Fix: say which signals the test checks (no `rowsInserted`/`rowsRemoved`/reset), or make `_reorder` emit nothing when the order is unchanged.

**Decisions**:

dismiss

**Changes**:

dismiss
