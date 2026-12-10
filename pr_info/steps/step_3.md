# Step 3 — `Show favourites` filter, toolbar toggle, Favourites group re-expand

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement **Step 3** as described in
> `pr_info/steps/step_3.md`. Steps 1–2 are done. Write the tests first, then the code. Run
> mypy, ruff and the tests of the changed modules: unit filter for the core tests, marker
> `hub_ui_integration` for `tests/hub/ui/test_favourites.py` and `tests/hub/ui/test_window_chrome.py`.
> One commit.

## Goal

A toolbar toggle `Show favourites` (default on, saved in `filters.show_favourites`).
On: today's behaviour (Favourites group pinned on top, favourites exempt from the Show toggles).
Off: no Favourites group; rows picked only by favourite selectors are dropped; other favourite
rows go through the Show toggles like normal rows. Applies to label and local favourites alike.
The Favourites group expands again whenever it reappears.

## WHERE

- `src/mcp_coder/hub/core/settings.py` — `DEFAULTS["filters"]["show_favourites"] = True`
- `src/mcp_coder/hub/core/filters.py` — `Filters.show_favourites`, `from_settings`, `_passes`, module docstring
- `src/mcp_coder/hub/core/publish.py` — skip `lift_favourites` when off
- `src/mcp_coder/hub/core/ui_registry.py` — new `ToolbarToggle`
- `src/mcp_coder/hub/ui/favourites.py` — reset the expand-once flag
- Tests: `tests/hub/core/test_filters.py`, `tests/hub/core/test_publish.py`,
  `tests/hub/core/test_ui_registry.py`, `tests/hub/ui/test_favourites.py`, `tests/hub/ui/test_window_chrome.py` (if it pins the toggle set)

## WHAT

```python
# filters.py
@dataclass(frozen=True)
class Filters:
    show_bot: bool = True
    show_human: bool = True
    show_unassigned: bool = True
    show_favourites: bool = True      # new; from_settings reads filters.show_favourites

# ui_registry.py — between show_unassigned (30) and launch_interactive (35)
ToolbarToggle("show_favourites", "Show favourites", 32, "filters.show_favourites")
```

## HOW

- `apply_toggle` already routes `filters.*` keys through `set_filters` with
  `replace(filters, **{field: value})`; the new field is all it needs.
- `window_chrome._toggle_checked` reads `Filters` attributes; no change.
- `publish.build_snapshot`: build `filters = Filters.from_settings(settings)` once, pass it to
  `apply_filters`, and
  `groups = lift_favourites(grouped, rows) if filters.show_favourites else grouped`.
- `ui/favourites.py`: in `on_layout`, when the Favourites index is invalid set `done = False`,
  so the next appearance expands it again. A user collapse while the group stays visible is
  still respected. Update the module docstring.

## ALGORITHM

```text
_passes(row, filters):
  if is_favourite(row):
      if filters.show_favourites: return True
      if set(row.selected_by) <= FAVOURITE_SELECTORS: return False     # picked only as a favourite
  ... existing Show bot / human / unassigned rules unchanged ...
```

## DATA

- `Filters.to_dict()` now has four keys: `show_bot`, `show_human`, `show_unassigned`, `show_favourites`.
- `TOOLBAR_TOGGLES` has 6 entries; the monkeypatch test that appends one expects 7.

## Tests (write first)

`tests/hub/core/test_filters.py`:
- update the `to_dict` / default equality pins for the new field.
- `show_favourites=False`: a row with `selected_by=("favourites",)` or `("local_favourites",)` is dropped;
  a row with `("active", "favourites")` is hidden by Show bot off like a normal row and shown when it passes.
- `show_favourites=True`: favourites still pass every Show toggle (existing test).

`tests/hub/core/test_publish.py`:
- Show favourites off → no group with `FAVOURITES_KEY`; a favourite that is also active
  appears in its normal place; a favourite-only row is absent.

`tests/hub/core/test_ui_registry.py`: toggle list pin gets `("show_favourites", "Show favourites", 32, "filters.show_favourites")`; the count after appending becomes 7.

`tests/hub/ui/test_favourites.py` (marker `hub_ui_integration`): snapshots with group → without
group → with group: the group is expanded again on its second appearance. The existing
"user collapse is respected" test stays green.

`tests/hub/ui/test_window_chrome.py`: the toolbar shows a `show_favourites` action, checked by
default, and toggling it calls `set_filters` with `show_favourites=False`; the value survives a
new window on the same `hub.json`.
