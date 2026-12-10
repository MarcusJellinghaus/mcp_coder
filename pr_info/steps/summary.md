# Summary — #1730 feat(hub): highlight active human-step issues that nobody is assigned to

Part of epic #1719.

## Goal

An open issue at a human step (`status-04:plan-review`, `status-07:code-review`, …)
with **no assignee** gets no interactive session (sessions start only for issues
assigned to the hub user) and today often shows as an uncoloured row. It should:

1. turn **yellow** with the reason `nobody assigned — no session will start`
   (higher levels from the label or other contributors still win; the reason is
   listed with them);
2. never hide a **red-or-higher** row through **Show unassigned** off; yellow-only
   unassigned rows stay hidden as today.

Next Action stays `assign to a human`; the fix for the user is the existing
**Assign to me** row action. Tray: no code change (it counts / notifies only
red-or-higher rows; yellow only tints the icon when no red row exists).

## Architectural / design changes

- **New row contributor `unowned`** (`hub/core/assess/unowned.py`, order **170**),
  registered in `CONTRIBUTORS` right after `relations` (160). It is a pure
  per-row rule like the others: it reads the draft written by `status` (100),
  `attention` (120) and `hold` (150) and calls `draft.raise_attention`. Running
  after `attention` puts its reason after the label reason; running before
  `next_action` (330) keeps it independent of the session texts, so rows with a
  live session or "sessions unknown" are covered too.
- **Predicate** (inline in `contribute`, one early return): issue cached and
  `state == "open"`, not `draft.context`, `draft.status` not `None`,
  `status.session_eligible`, not `status.default` (01), `status.internal_id !=
  AWAITING_BLOCKER_ID` (01b), not `draft.held`, `facts.key not in
  ctx.links.is_parent`, `draft.assignment == "none"`.
  - The open check is needed: `select_active` also picks closed issues that
    still have a session, so non-context does not imply open.
  - The parent check is needed: an epic-label parent is not held.
- **Filter stage** (`hub/core/filters.py` `_passes`): the final Show-unassigned
  check gains `and row.attention < Attention.RED`. It is not an early
  `return True`, so Show bot / Show human (and #1721's Show favourites rule)
  still apply to red rows. `RowView.attention` is already set before filtering.
- No change to ranking (`priority`), Next Action, actions, tray, or settings.

## Files created / modified

| Path | Change | Step |
|---|---|---|
| `src/mcp_coder/hub/core/assess/unowned.py` | **new** — `UNOWNED_REASON`, `UnownedContributor` | 1 |
| `src/mcp_coder/hub/core/assess/__init__.py` | register `UnownedContributor()` after `RelationsContributor()` | 1 |
| `tests/hub/core/assess/test_unowned.py` | **new** — spec test + one parametrised case table | 1 |
| `tests/hub/core/assess/test_next_action.py` | `test_contributor_spec` list / indices; extend `test_assign_to_a_human` | 1 |
| other full-pipeline tests (only if the unit suite reports them) | expectations for unassigned 04 rows gain yellow + reason | 1 |
| `docs/hub/data-model.md` | `attention` row: new source; Show-filter exemption sentence | 1, 2 |
| `src/mcp_coder/hub/core/filters.py` | `_passes` red exemption; module + `_passes` docstrings | 2 |
| `tests/hub/core/test_filters.py` | one parametrised test of the exemption | 2 |
| `tests/hub/core/test_notify.py` | one parametrised tray test: yellow unowned row with / without a red row | 2 |
| `docs/hub/requirements.md` | R-03: red-or-higher rows are not hidden by Show unassigned | 2 |

## Steps

1. `step_1.md` — `unowned` contributor (yellow + reason), tests, data-model attention row.
2. `step_2.md` — Show unassigned exemption for red-or-higher rows, tests, docs.

## Note on #1721

#1721 also edits `filters.py` `_passes`, its docstrings, `test_filters.py` and the
Show-filter exemption sentence in `docs/hub/data-model.md`. No #1721 symbol is
used here, but step 2 edits the same text: **step 2 must not start until #1721
has merged**, and the branch must first be rebased onto `main` with #1721
included. Step 2's docstring and doc edits are written on top of #1721's
wording, not the current text. Step 1 touches none of this text (in
`data-model.md` it edits only the `attention` row of the RowView table).
