# Step 8 — Docs

## LLM prompt
Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_8.md`) only.
Steps 1–7 are done. Docs only, no code. One commit.

## WHERE / WHAT
Describe the feature as built (see the summary's design table). Keep each doc's existing
table format and wording style; add rows or extend existing rows, don't restructure.

- `docs/hub/requirements.md` — new requirement next to R-100: View → Also show labels…
  lists open issues with chosen labels; label-only issues in "Label: X" groups after
  Favourites; the Labels column (hidden by default, filterable).
- `docs/hub/architecture.md`
  - Row selectors table row and the "Context and rows" paragraph: `extra_labels` (every scope, `view.extra_labels`).
  - Grouping hook row: `lift_label_groups` runs after `lift_favourites` (also when Show favourites is off), moves rows with `selected_by == ("extra_labels",)` (with Show favourites off also rows picked by `extra_labels` plus favourite selectors only) into groups keyed `("label:<casefolded name>", 0)`, placed right after Favourites, kept pinned under any sort.
- `docs/hub/data-model.md` — scopes paragraph: `extra_labels` runs in every scope; the `LABELS` cell (non-status labels) next to the favourites/cells notes; label-only rows are context rows.
- `docs/hub/data-inventory/row-view.md` — `selected_by` and `context` rows mention `extra_labels`; `cells` row lists `LABELS`; Labels column (blank on PR rows).
- `docs/hub/data-inventory/work-groups.md` — new "Label: X groups" row next to the Favourites group row; context rows row mentions `extra_labels`; note that in View All the groups stay empty.
- `docs/hub/data-inventory/hub-memory-and-settings.md` — new `hub.json` `view.extra_labels` row: `list[str]`, default `[]`, cleaned by `clean_extra_labels` (strings only, casefolded dedupe, order kept), written by `HubEngine.set_extra_labels` from View → Also show labels…, saved in the checklist's display order, change re-publishes without a poll.

## DATA
None.

## Tests
None (docs only).
