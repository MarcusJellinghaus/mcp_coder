# review-plan review log 1

## Round 1 — 2026-12-10

**Findings**:

pr_info/steps/step_6.md:41 — low — `QTimer.singleShot(0, self._apply_palette)` has no context object. When a test fixture restores the app palette at teardown, it can queue a call to a window that qtbot then deletes, and later tests would see "C++ object already deleted". Use the receiver-context overload `QTimer.singleShot(0, self, self._apply_palette)` so Qt drops the call when the window is destroyed.
pr_info/steps/step_6.md:16 — low — The `_built` class flag is not needed: a `singleShot(0, …)` queued during `__init__` only fires after `__init__` returns. Drop the flag and its guard (KISS).
pr_info/steps/step_1.md:86 — low — Asserting `len(_hub_windows()) == 0` inside the spy assumes no other hub window is alive in the xdist worker. Compare against the count taken before `run_hub`, as `test_second_hub_exits_when_lock_is_held` already does.
pr_info/steps/step_1.md:23 — low — The PySide6 `>=6.8` pin is planned as an implementation-step edit. The knowledge base (python.md) says requirement changes go into `pyproject.toml` during planning, so implementation starts in the updated environment.
pr_info/steps/step_2.md:53 — low — The test of where the Theme submenu sits in the View menu checks `main_window._build_view_entries`, but the plan puts it in `tests/hub/ui/test_theme.py`. Per test-mirrors-source, put that placement test in `tests/hub/ui/test_main_window.py`; keep the `build_theme_menu` and `_choose` tests in `test_theme.py`.

**Decisions**:

tasks

- In pr_info/steps/step_6.md (around line 41), change the planned `QTimer.singleShot(0, self._apply_palette)` to the receiver-context overload `QTimer.singleShot(0, self, self._apply_palette)`. Add a short note that this lets Qt drop the queued call once the window is destroyed.
- In pr_info/steps/step_6.md (around line 16), remove the `_built` class flag and its guard from the plan. A `singleShot(0, ...)` queued during `__init__` only fires after `__init__` returns, so the flag is not needed.
- In pr_info/steps/step_1.md (around line 86), change the planned spy assertion `len(_hub_windows()) == 0` so it compares against a hub-window count taken before `run_hub`, following the pattern in `test_second_hub_exits_when_lock_is_held`.
- Apply the PySide6 `>=6.8` requirement pin to `pyproject.toml` now, as a planning change. Remove that edit from the implementation tasks in pr_info/steps/step_1.md (around line 23) and add a note that the pin is already in place.
- In pr_info/steps/step_2.md (around line 53), move the planned test of where the Theme submenu sits in the View menu (the one that checks `main_window._build_view_entries`) into `tests/hub/ui/test_main_window.py`. Keep the `build_theme_menu` and `_choose` tests in `tests/hub/ui/test_theme.py`.

**Changes**:

applied
applied
applied
applied
applied
applied

## Round 2 — 2026-12-10

**Findings**:

pr_info/steps/step_4.md:46 — medium — The dark chrome tint `Window.darker(130)` does not fix the issue's first complaint. On the Windows dark `Window` `#1e1e1e` (the issue's own measurement, "on `#1e1e1e`"), it gives `#171717`, a lightness step of about 7, so the menu bar and toolbar tint still barely differs from its surroundings. Pick a derivation with a visible absolute step, for example `Window.lighter(...)` or a blend toward `Mid`/`Button`. Pin it with a test of the minimum lightness difference on a `#1e1e1e` window, not only the factor (lightness values worked out by hand, not run). The same rule is in pr_info/steps/summary.md:21.
pr_info/steps/summary.md:48 — low — The docs list leaves out `docs/hub/architecture.md:193`, which still says `Extra hub = ["PySide6"]`. That is stale now that `pyproject.toml` pins `PySide6>=6.8`. Add this one-line update to Step 1's docs edits.

**Decisions**:

tasks

- In pr_info/steps/step_4.md (around line 46) and pr_info/steps/summary.md (around line 21), replace the dark chrome tint `Window.darker(130)` with a derivation that gives a visible absolute lightness step on a `#1e1e1e` window. Examples: `Window.lighter(...)` with a suitable factor, or a blend toward `Mid`/`Button`. Add a planned test that sets a `#1e1e1e` window color and asserts a minimum lightness difference between the chrome tint and the window, instead of only checking the factor.
- In pr_info/steps/summary.md (around line 48) and Step 1's docs edits, add the update to `docs/hub/architecture.md:193`: change `Extra hub = ["PySide6"]` to match the `PySide6>=6.8` pin in `pyproject.toml`.

**Changes**:

applied
applied
applied

## Round 3 — 2026-12-10

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
