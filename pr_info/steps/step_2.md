# Step 2: the grouper places closed rows by `closed_groups`

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step only
(`pr_info/steps/step_2.md`). Step 1 (`LinkIndex.closed_groups`) is done. Write
the tests first, then the code, then run the project's checks. One commit for
this step.

## WHERE

- `src/mcp_coder/hub/core/groups.py` — `WorkGroupGrouper.group` and the class
  docstring
- `tests/hub/core/test_groups_nesting.py` — new tests (not `test_groups.py`,
  which is near the file size cap)

## WHAT

No new functions. `WorkGroupGrouper.group(rows, links, issues)` keeps its
signature.

## HOW

In `WorkGroupGrouper.group`:

```python
members_of = {...from links.components...}            # unchanged
for row in rows:
    closed_group = links.closed_groups.get(row.key)
    if closed_group is not None:
        members_of.setdefault(closed_group, []).append(row.key)
by_group: group of a row = links.components.get(row.key)
                           or links.closed_groups.get(row.key)
                           or row.key   (written with explicit `is None` checks)
```

`tree.group_node(group_key, members_of.get(group_key, [group_key]))` is
unchanged. Only closed **rows** are added to members; closed issues that are
not rows are not. Nesting, header, labels and summaries need no change:
`links.epics` already lists closed children of open epics, so `nest_group`
nests a closed row under its open parent; a closed epic is not in
`is_parent`, so its rows sit at the group's top level, and the group node is
label-only `#N <title>` (no summary) when the epic is not a row.

Docstring of `WorkGroupGrouper`: membership comes from `links.components`
for open issues and `links.closed_groups` for closed rows; closed issues that
are not rows never become members.

## ALGORITHM

```
members_of[group] = open members from components
for each row with an entry in closed_groups: append row.key to members_of[that group]
for each row in priority order: record its group (components, closed_groups, own key)
return group_node(group, members_of.get(group, [group])) per recorded group
```

## DATA

Unchanged: `list[GroupNode]`.

## TESTS

In `tests/hub/core/test_groups_nesting.py`, reusing `_row`, `_links`,
`_issues`, `_shape`, `leaf`, `WorkGroupGrouper`. A closed issue is
`make_issue(n, state="closed")`; a kept merged row is `_row(n, context=True,
selected_by=("kept_merged",))`; a closed session row is `_row(n)` (selected by
`active`, `context=False`) with its own `attention`.

Test-helper changes these tests need:

- `_row`: add a `selected_by` parameter (default: the current fixed value,
  `FAV` when `favourite`, else `("active",)`) and pass it on to `make_row`
  instead of the fixed value; passing `selected_by` through `**overrides`
  today raises a `TypeError` (duplicate keyword).
- `_group`: add an `issues` argument (default `_issues()`) passed to
  `WorkGroupGrouper().group`, so a test can pass issues that include the
  closed ones (e.g. `{**_issues(), _key(10): make_issue(10, state="closed")}`);
  without issue 10 the label is `#10`, not `#10 Issue 10`.

- closed row nested under its open parent: closed 7 in
  `epics={EPIC: (SUB, 5, 7), SUB: (3, 4)}`, `closed_groups={7: EPIC}`; rows
  `[1, 5, kept 7]` with a work-order position for 5 → `("1", ["5", "7"])`; the
  kept merged row is last. Also a variant under the sub-epic
  (`SUB: (3, 4, 7)`) → `7` under `2`, last.
- blocked-by member at the group's top level: closed 8 not in `epics`,
  `closed_groups={8: EPIC}`; rows `[1, 5, kept 8]` → `("1", ["5", "8"])`.
- group with only closed rows / closed epic as label: closed 10, 11, 12,
  `closed_groups={10: 10, 11: 10, 12: 10}`; rows `[11, 12]` →
  `[("#10", ["11", "12"])]`, label `#10 Issue 10`, `summary is None`, key
  `(repo, 10)`.
- closed epic as row: same, rows `[10, 11, 12]` → `[("10", ["11", "12"])]`.
- closed session row: closed 7 as a session row with `Attention.RED` in the
  epic's group → it sits under `1`; no "last" assertion, only placement.
- no link: closed 13 with `closed_groups={13: 13}` → `[leaf(row)]`.

Slow or integration tests: none.
