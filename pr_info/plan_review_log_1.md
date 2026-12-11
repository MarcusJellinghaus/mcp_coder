# review-plan review log 1

## Round 1 — 2026-12-11

**Findings**:

pr_info/steps/step_2.md:144 — medium — The routing test calls `refresh_action.trigger()` and then `full_refresh_action.trigger()` back to back. The first trigger disables both actions. They are only re-enabled by `_refresh_done`, which runs later from the queued `bridge.invoke`, even when FakeEngine's future is already resolved. In Qt 6, `trigger()` does nothing on a disabled action, so the second and third triggers never reach `engine.refresh` and the expected `(None, True)` entries never appear (analytical, from Qt 6 `QAction::activate`). Fix: wait with `qtbot.waitUntil(refresh_action.isEnabled)` between triggers, or use a fresh window for each case.
pr_info/steps/step_2.md:59 — low — The initial tooltip `Refresh all (F5)` is never set. `_build_refresh_actions` (WHAT line 59 and HOW line 84) sets only text, iconText and shortcut, and `setToolTip` happens only in `_refresh_done`. Qt's default tooltip would be the action text, which fails the placement test at line 143. Add `setToolTip(REFRESH_TOOLTIP)` to `_build_refresh_actions`.
pr_info/steps/step_2.md:148 — low — The issue's acceptance item "During a rate-limit pause the button stays enabled" has no test. Add a case where `engine.refresh_future = resolved(RefreshOutcome.PAUSED)`, then wait until both actions are enabled again and the busy label is hidden. This also covers the path where the future is already resolved when the callback is added.
pr_info/steps/step_1.md:109 — low — The issue says groups come "in order of first appearance, with a separator between groups". The `_build_toolbar` algorithm instead adds a separator and label each time the group changes in the order-sorted list. If a group's toggles are not next to each other by `order`, its label appears twice. Either group the toggles by first appearance of their group, or say in the plan that toggles of one group must have adjacent orders.

**Decisions**:

tasks

- In pr_info/steps/step_2.md (routing test, ~line 144): between successive triggers of refresh_action / full_refresh_action, wait with `qtbot.waitUntil(refresh_action.isEnabled)` (or use a fresh window per case). In Qt 6, trigger() on a disabled action does nothing, so the later triggers would never reach engine.refresh.
- In pr_info/steps/step_2.md, `_build_refresh_actions` (WHAT ~line 59 and HOW ~line 84): add `setToolTip(REFRESH_TOOLTIP)` so the initial tooltip is 'Refresh all (F5)' before `_refresh_done` has ever run.
- In pr_info/steps/step_2.md tests (~line 148): add a test for the rate-limit pause. Set `engine.refresh_future = resolved(RefreshOutcome.PAUSED)`, trigger refresh, then wait until both actions are enabled again and the busy label is hidden.
- In pr_info/steps/step_1.md `_build_toolbar` algorithm (~line 109): group the toggles by the first appearance of their group, keeping the order within each group and putting one separator and label between groups. This way a group's label cannot appear twice when its orders are not adjacent.

**Changes**:

applied
applied
applied
applied
applied

## Round 2 — 2026-12-11

**Findings**:

pr_info/steps/step_2.md:154 — low — The busy test says `footer.busy` is "visible", but `make_hub_window` never shows the window, so `isVisible()` always returns False. Assert with `footer.busy.isVisibleTo(footer)`, as the existing `test_footer.py` tests do. The same applies to the footer test at line 134 and the busy-hidden checks at lines 155–157.

**Decisions**:

tasks

- In pr_info/steps/step_2.md, check busy-label visibility with `footer.busy.isVisibleTo(footer)` instead of `isVisible()`, matching the existing test_footer.py tests. make_hub_window never shows the window, so `isVisible()` is always False. Apply this to the busy test (~line 154), the footer test (~line 134) and the busy-hidden checks (~lines 155–157).

**Changes**:

applied
applied

## Round 3 — 2026-12-11

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
