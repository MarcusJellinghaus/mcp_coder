# Step 7 — Docs

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement **Step 7** as described in
> `pr_info/steps/step_7.md`. Steps 1–6 are done. Only docs change. Run the full unit suite once
> (unit filter from the summary), mypy and ruff. One commit.

## Goal

The hub docs describe local favourites, the `Show favourites` filter and the revised decision.

## WHERE / WHAT

- `docs/hub/open-decisions.md` — D-11: favourites by label **or** a local `hub.json` list
  `favourites.local` (per machine, written by the hub, not hand-maintained config); the old
  "Rejected: a config list" reason no longer holds.
- `docs/hub/requirements.md` — R-100: add local favourites (Add / Remove from the row menu,
  View → Add favourite…, pruning of closed issues) and the `Show favourites` toggle.
- `docs/hub/data-model.md`:
  - §scopes line: favourites = `favourites` + `local_favourites` selectors.
  - line on favourite membership: `is_favourite` = either selector in `selected_by`; replace
    "the Show-filter exemption" with the `Show favourites` rule (on: exempt and lifted; off:
    favourite-only rows dropped, others filtered normally, no lift).
  - `hub.json` keys: add `favourites.local` and `filters.show_favourites`; keep the sentence that
    the favourite **label** is a `labels.json` entry.
  - `context` row: local favourites outside Active are context rows too.
- `docs/hub/data-inventory/hub-memory-and-settings.md` — rows for `favourites.local`
  (writer: `HubEngine.set_local_favourite`, prune after a full publish) and `filters.show_favourites`.
- `docs/hub/data-inventory/work-groups.md` — Favourites group: derived from `is_favourite`
  (both selectors); skipped when Show favourites is off; context-rows line mentions local favourites.
- `docs/hub/data-inventory/row-view.md` — `context` and `cells` notes: `local_favourites` in
  `selected_by`; Title `★ ` marker.
- `docs/hub/architecture.md` — row selectors list (`local_favourites`, every scope); grouping hook
  (`lift_favourites` skipped when Show favourites is off).

## HOW

- Keep each table's column layout; edit cells, don't restructure.
- No issue numbers in the docs text beyond the existing F-/R-/D- ids.

## Checks

- `mcp__mcp-workspace__search_files` for `Show-filter exemption` and `Rejected: a config list`
  in `docs/hub/` returns nothing.
- Full unit suite, mypy, ruff pass.
