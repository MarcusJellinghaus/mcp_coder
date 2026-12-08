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
