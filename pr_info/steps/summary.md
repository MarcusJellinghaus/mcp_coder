# Summary — #1819: Blocked by column, blocked marker before the title, drop ⇢ / ⇠

## Goal

Blocking shows today as `⊘` in the Issue cell, as `⇢` / `⇠` before the title
(same work group only), and as blocker numbers only in the Next Action text and
the Order tooltip. After this change:

- A new **Blocked by** column lists a row's open blockers as short refs
  (`#111, #42 (owner/repo)`); it sorts and filters.
- The blocked marker **🛑** sits at the start of the Title cell
  (`🛑 📌 ★ title`; a sub-issue reads `↳ 🛑 ★ title`). The Issue cell keeps only
  the label-hold marker `⏸`.
- `RelationsContributor` no longer emits `⇢` (blocked by) or `⇠` (blocks).

## Architectural / design changes

- **No new data, no new cell.** The column is a pure function of
  `row.hold_reasons` (the `BlockerHold`s the `hold` contributor already sets),
  so it covers blockers in any group and unshown repos — the same source as the
  bot's hold decision.
- **One data tweak:** `blocker_holds` sets `more=count` on the count-only hold
  (refs unknown) so the column can show `N open`. `_hold_text` (Next Action)
  reads `.more` only when refs exist, so its text is unchanged.
- **One helper per column concern**, all derived from the row's `BlockerHold`s:
  text, sort key `(total, blocker IssueKeys)`, filter values (`refs or (text,)`)
  and tooltip (each hold's own text, one per line). IssueKeys sort numerically.
- **Marker moves, not duplicated:** `BLOCKER_MARKER` becomes `"🛑 "` (trailing
  space, like `PINNED_MARKER`) and is a Title prefix; `hold_markers` returns only
  `⏸ `; the Issue tooltip lists only label holds (`HELD_TIP` only when one
  exists). The Title sort key stays `row.title.casefold()`. The marker shows on
  every issue row with an open blocker (headers, Pinned & starred children,
  context rows), because the tree model renders `_title_text` everywhere.
- **Relations shrink:** `RelationsContributor` keeps only `SUB_ISSUE_OF` (`↳`).
  The plumbing (`Relation`, `RELATIONS`, `relation_parts`,
  `RowView.relation_prefix` / `relation_lines`, `_shows_relations`) stays; the
  second of #1818 / #1819 to land deletes it.
- **Unchanged on purpose:** Next Action keeps `on hold: blocked by …`
  (Decision 6); the hold why-line `blocks …` and the Order tooltip keep
  "blocks" (Decision 13); `hub/ui` needs no change; table state is keyed by
  column id, so the new column restores with its spec defaults.

## Files

Created:

- `src/mcp_coder/hub/core/columns/blocked_by.py` — `BLOCKED_BY_COLUMN`
- `tests/hub/core/columns/test_blocked_by.py`

Modified:

- `src/mcp_coder/hub/core/assess/hold.py` — count-only `more=count`
- `src/mcp_coder/hub/core/columns/__init__.py` — register the column
- `src/mcp_coder/hub/core/columns/basic.py` — marker moves to the Title
- `src/mcp_coder/hub/core/assess/relations.py` — drop `⇢` / `⇠`
- `tests/hub/core/assess/test_hold.py`
- `tests/hub/core/columns/test_basic.py`
- `tests/hub/core/test_column_filters.py`
- `tests/hub/core/columns/test_filter_values.py`
- `tests/hub/ui/test_filter_header.py`
- `tests/hub/core/assess/test_relations.py`
- `tests/hub/ui/test_tree_model_roles.py`
- `docs/hub/requirements.md` (R-10, R-21)
- `docs/hub/data-model.md` (PR-rows paragraph, `hold_reasons` and `held` rows)
- `docs/hub/data-inventory/holds.md`, `docs/hub/data-inventory/row-view.md`

## Steps

1. Blocked by column (+ count-only `more=count`, registry, docs for the column).
2. Blocked marker moves from the Issue cell to the Title cell (+ docs).
3. Drop `⇢` / `⇠` from `RelationsContributor`.
