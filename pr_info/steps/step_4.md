# Step 4 — Rows and view modes: groups scope, `group_members` selector, two view modes

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_4.md`), then issue #1576 (Scope → Work groups: row selector and view modes; View modes and filters).
> Implement test-first: write and update the tests below, see them fail, implement, and run format, pylint, mypy and the fast unit tests.
> Commit once with message `feat(hub): groups scope with group_members selector and group view modes`.

## WHERE

- `src/mcp_coder/hub/core/rows/basic.py`: `ACTIVE_SELECTOR` scopes.
- `src/mcp_coder/hub/core/rows/group_members.py`: new.
- `src/mcp_coder/hub/core/rows/__init__.py`: register.
- `src/mcp_coder/hub/core/view_modes.py`: two modes.
- `tests/hub/core/rows/test_basic.py`, `tests/hub/core/rows/test_group_members.py` (new), `tests/hub/core/test_view_modes.py`

## WHAT

```python
# rows/basic.py
ACTIVE_SELECTOR = RowSelector("active", 100, frozenset({"active", "groups", "all"}), select_active)

# rows/group_members.py
def select_group_members(issues, facts, selected, ctx) -> set[IssueKey]
GROUP_MEMBERS_SELECTOR = RowSelector("group_members", 150, frozenset({"groups"}), select_group_members)

# rows/__init__.py
ROW_SELECTORS = [ACTIVE_SELECTOR, GROUP_MEMBERS_SELECTOR, ALL_OPEN_SELECTOR]

# view_modes.py
ACTIVE_GROUPS = ViewMode("active_groups", "Active groups", 20, "groups", "colours")
NEXT_IN_GROUPS = ViewMode("next_in_groups", "Next tasks in groups", 30, "groups", "next")
VIEW_MODES = [ACTIVE, ACTIVE_GROUPS, NEXT_IN_GROUPS, ALL]
```

## ALGORITHM (`select_group_members`)

```
del issues, facts
components = ctx.links.components
wanted = {components[k] for k in selected.get("active", frozenset()) if k in components}
return {k for k, group in components.items() if group in wanted}
```

`components` only holds open cached issues of shown repos, so the picks are exactly the open members. Rows the `active` selector did not pick become context rows through `assess_row`, which is unchanged.

## HOW

- The highlight stage (`apply_highlight`) is unchanged: `next` already dims rows outside `links.next_to_pick`.
- The toolbar reads `VIEW_MODES` sorted by `order`, so no UI change is needed.

## Tests

`tests/hub/core/rows/test_group_members.py`:
- An active member pulls in its epic and its not-started siblings.
- A component without an active row adds nothing.
- Keys missing from `components` (e.g. a closed session issue) add nothing.
- Through `run_selectors(ROW_SELECTORS, "groups", …)` with a `LinkIndex` from `build_work_groups`:
  - the epic and its siblings get `selected_by == ("group_members",)`;
  - active rows get `("active", "group_members")`.

`tests/hub/core/rows/test_basic.py`:
- Update the registry pin to `[ACTIVE_SELECTOR, GROUP_MEMBERS_SELECTOR, ALL_OPEN_SELECTOR]`.
- Pin `ACTIVE_SELECTOR.scopes == {"active", "groups", "all"}`.

`tests/hub/core/test_view_modes.py`:
- Update `test_registered_modes`: four modes, ids, scopes, highlights, orders ascending.
- Add the new ids to `test_resolve_known`.
- The unknown-id cases (`None`, `""`, `"groups"`, `"unknown"`) stay: `"groups"` is a scope, not a mode id.
