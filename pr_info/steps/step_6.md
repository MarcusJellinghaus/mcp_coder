# Step 6 — Publish stage, PR group, pinned last under sort

## LLM prompt

Read `pr_info/steps/summary.md`, then implement **this step only**
(`pr_info/steps/step_6.md`). Steps 1–5 are done. Write the tests first, then the code.
Run mypy, ruff and the pytest commands below; all must pass. One commit.

## WHERE

- `src/mcp_coder/hub/core/groups.py` (modify)
- `src/mcp_coder/hub/core/publish.py` (modify `build_snapshot`; keep the addition to
  ~25 lines, the file is ~520 lines)
- `src/mcp_coder/hub/ui/tree_model.py` (modify `_sorted`, a few lines; the file is ~630)
- `tests/hub/core/test_publish_pr_rows.py` (new)
- `tests/hub/core/test_engine_local_favourites.py` (extend; favourite toggle on a PR row)
- `tests/hub/ui/test_pr_rows_ui.py` (new, `pytestmark = pytest.mark.hub_ui_integration`,
  same `importorskip` lines as `tests/hub/ui/test_tree_model.py`)

## WHAT

```python
# groups.py
PR_GROUP_KEY: GroupKey = ("", -1)
"""Sentinel key of the label-only Pull requests without issue group; no issue has number -1."""
PR_GROUP_LABEL = "Pull requests without issue"

def append_pr_group(nodes: Sequence[GroupNode], rows: Sequence[RowView]) -> list[GroupNode]:
    """Return ``nodes`` plus a label-only PR group holding the ``kind == "pr"`` rows (none → unchanged)."""
```

## HOW (`build_snapshot`)

- After `finish` is made and the issue rows are highlighted:
  - `pr_stale = frozenset({PR.name, ISSUE}) if OPEN_PRS.name in stale_globals and not paused else frozenset()`;
  - `pr_rows = build_pr_rows(global_facts.get(OPEN_PRS) value, ctx, shown, pr_stale)`.
    `build_pr_rows` sets `local_favourites` from the current `ctx.settings` (step 4), so
    a favourite toggle shows on the next re-publish, without a `pr_health` poll;
  - `scope_rows = apply_highlight(assessed, ...) + tuple(finish(row, False) for row in pr_rows)`.
    PR rows are never dimmed.
- `rows = apply_filters(scope_rows, ...)` as today. The Show toggles pass PR rows
  (`category None`); a PR row picked only by `local_favourites` is hidden with Show
  favourites off; column filters apply.
- `grouped = registries.grouper.group([r for r in rows if r.kind == "issue"], links, issues)`
- `grouped = append_pr_group(grouped, rows)`
- `groups = lift_favourites(grouped, rows) if filters.show_favourites else grouped`
  (unchanged; it already drops an emptied PR group).
- The first-seen loop keeps reading `assessed` (issue rows only). Do not touch
  `engine.py`: `active_keys` / `record_seen_active` read only rows with `"active"`, which
  PR rows never carry.
- `tree_model._sorted`: `last = [g for g in groups if g.key == PR_GROUP_KEY]`. Leave
  them out of `rest` and return `pinned + sorted(keyed) + keyless + last`.

## ALGORITHM

```
pr_rows   = build_pr_rows(OPEN_PRS value, ctx, shown, pr_stale)
scope     = highlighted issue rows + [finish(r, dimmed=False) for r in pr_rows]
rows      = apply_filters(scope, ...)
grouped   = grouper.group(issue rows of rows) ; grouped = append_pr_group(grouped, rows)
groups    = lift_favourites(grouped, rows) if show_favourites else grouped
```

## DATA

`HubSnapshot.scope_rows` / `rows` contain PR rows. `groups` ends with
`GroupNode(key=PR_GROUP_KEY, label=PR_GROUP_LABEL, row=None, children=[pr rows], summary=None)`
when PR rows remain.

## Tests (write first)

`tests/hub/core/test_publish_pr_rows.py`. Follow the `PublishInputs` / `Registries`
setup of `tests/hub/core/test_publish_column_filters.py`; put an `OPEN_PRS` fact into
the state's global facts.

- A PR row lands in the last group, keyed `PR_GROUP_KEY`, after the issue groups.
- An issue row whose `PR` fact has `pr_number=7` shows PR 7 in its PR cell. With
  `OPEN_PRS` holding only PR 8, no row exists in both places.
- A favourite PR row (`local_favourites`) is lifted into Favourites (first); the PR group
  disappears when it held only that row; with Show favourites off a favourite-only PR
  row is hidden.
- View mode "Next tasks in groups": PR rows have `dimmed False`.
- No `OPEN_PRS` fact, or empty rows → no PR group, today's snapshot.
- A PR row of a repo with Show off is not listed.

`tests/hub/core/test_engine_local_favourites.py` (extend; seed an `OPEN_PRS` global
fact the way the file seeds its other facts, no `pr_health` poll between the steps):

- PR row in mode All (`selected_by == ("unlinked_prs",)`): `engine.set_local_favourite(key, True)`,
  wait for the re-publish → the row's Title render text starts with `★ `, the row sits in
  the `FAVOURITES_KEY` group, `ADD_FAVOURITE.applies` (`_applies_add`) is False and
  `REMOVE_FAVOURITE.applies` (`_applies_remove`) is True. `set_local_favourite(key, False)`
  → no `★ `, back in the `PR_GROUP_KEY` group, Add True, Remove False.
- Favourite-only PR row in mode None (`OPEN_PRS` row with `selected_by == ()`, key in
  `favourites.local`): it is listed; after `set_local_favourite(key, False)` and the
  re-publish it is gone from `snapshot.rows` and `snapshot.scope_rows`.

`tests/hub/ui/test_pr_rows_ui.py`:

- With an ascending sort on Status (and on Issue), the group with `PR_GROUP_KEY` stays
  the last top-level node and Favourites stay first.

## Checks

```
mcp__mcp-tools-py__run_pytest_check(markers=[<unit filter>], extra_args=["tests/hub/core/test_publish_pr_rows.py", "tests/hub/core/test_publish.py", "tests/hub/core/test_groups.py", "tests/hub/core/test_engine_local_favourites.py"])
mcp__mcp-tools-py__run_pytest_check(markers=["hub_ui_integration"], extra_args=["tests/hub/ui/test_pr_rows_ui.py", "tests/hub/ui/test_tree_model.py"])
mcp__mcp-tools-py__run_mypy_check
mcp__mcp-tools-py__run_ruff_check
```
