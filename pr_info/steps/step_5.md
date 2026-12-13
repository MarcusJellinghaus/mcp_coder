# Step 5 — Docs

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_5.md`)
only. Docs only, no code. Describe the current behaviour, not the change
history. One commit.

## WHERE

- `docs/hub/requirements.md` — R-14, R-43, R-100
- `docs/hub/architecture.md`
- `docs/hub/open-decisions.md` — D-11
- `docs/hub/data-model.md`
- `docs/hub/data-inventory/`: `hub-memory-and-settings.md`, `status-label.md`, `work-groups.md`, `row-view.md`, `pr.md`, `holds.md`, `issue.md`
- `docs/cli-reference.md` (~line 546: hub labels created by `define-labels` → `pinned`)
- `docs/getting-started/label-setup.md`

## WHAT

Find every mention with a case-insensitive search for `favourite` in `docs/`
and rewrite it with these facts:

- **Pinned:** open issues with a hub label flagged `"pinned": true`
  (default label `pinned`); 📌 before the title; on every machine.
- **Starred:** this machine only, `hub.json` `favourites.local`; row menu
  **Star** / **Unstar** (issue and PR rows; Star offered whenever the row is
  not starred), View → **Star an issue…** (Ctrl+Shift+F); ★ before the title.
  A row both pinned and starred shows `📌 ★ title`.
- **Group "Pinned & starred"**, switched by View → **Pinned & starred group**
  (checkable, default on, key `filters.show_favourites`). Not a toolbar
  button. On: the group is first and its rows pass every Show button. Off:
  no group; the rows stay in their work group or the PR group and follow
  the Show buttons; none is dropped for being only pinned or starred.
- Selector names `pinned` / `starred` (shown in "listed because").
- R-14: "Pinned & starred stays on top".
- D-11: two sources, one Pinned & starred group; keep its rationale.

Keep literal setting keys (`filters.show_favourites`, `favourites.local`)
and code identifiers that still exist (e.g. `lift_favourites`,
`FAVOURITES_KEY`) as they are.

## DATA

A final search of `docs/` and `src/mcp_coder/config/labels_schema.md` for
`favourite` finds only those setting keys and code identifiers.
