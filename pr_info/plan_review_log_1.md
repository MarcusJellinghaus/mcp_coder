# review-plan review log 1

## Round 1 — 2026-12-08

**Findings**:

`pr_info/steps/step_6.md:64` — medium — `show_filter_popup` never gives the `FilterPopup` a parent (`parent` defaults to `None`), and step 7's `on_click` (`pr_info/steps/step_7.md:62`) throws away the returned popup. With no Qt parent and no Python reference left, PySide deletes the popup as soon as it is shown, so the icon click would show nothing. Fix: build it with `parent=window` (`Qt.Popup` keeps it a separate popup window), or keep a reference in the step 7 closure; then the step 7 tests can also find it with `window.findChild(FilterPopup)`.

**Decisions**:

tasks

- In pr_info/steps/step_6.md (around line 64), change `show_filter_popup` so it creates the `FilterPopup` with `parent=window` (keeping the `Qt.Popup` window flag so it still opens as a separate popup window). Without a parent or a live Python reference, PySide deletes the popup as soon as it is shown. Update the step's description and its tests to match.
- In pr_info/steps/step_7.md (around line 62), make the `on_click` handler keep the popup alive: rely on the parented popup from step 6 or keep the returned reference. Change the step 7 tests to find the popup with `window.findChild(FilterPopup)` and check that it is visible after the icon is clicked.

**Changes**:

applied
applied
applied

## Round 2 — 2026-12-08

**Findings**:

`pr_info/steps/step_3.md:79` — low — The "hidden column" test only sets `default_visible=False` on a core spec. The core has no notion of visibility, so this test cannot fail and does not cover the acceptance criterion (a column hidden through H1b's column chooser keeps its filter). Better: in step 7, hide the Repo column with `window.tree.setColumnHidden` after a filter is set, and assert the rows stay filtered.
`pr_info/steps/step_4.md:48` — low — `FakeEngine.set_column_filters` only records the call. The `FakeEngine` class docstring (`tests/hub/conftest.py:333`) says every setter "write[s] through the store like the real engine", so the new setter makes that docstring wrong. Fix: write through the store with `self.settings.update(COLUMN_FILTERS_KEY, ..., notify=False)` as `set_filters` does, or reword the docstring.

**Decisions**:

tasks

- In pr_info/steps/step_3.md (around line 79), remove or reword the core 'hidden column' test that only sets `default_visible=False`. The core has no notion of visibility, so that test cannot fail. In pr_info/steps/step_7.md, add a GUI test that cover the acceptance criterion instead: set a filter on the Repo column, hide that column with `window.tree.setColumnHidden`, and assert the rows stay filtered.
- In pr_info/steps/step_4.md (around line 48), make `FakeEngine.set_column_filters` write through the store with `self.settings.update(COLUMN_FILTERS_KEY, ..., notify=False)`, the same way `set_filters` does. This keeps the `FakeEngine` docstring in tests/hub/conftest.py:333 true.

**Changes**:

applied
applied
applied

## Round 3 — 2026-12-08

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
