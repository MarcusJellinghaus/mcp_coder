# Step 9 — `WorkGroupGrouper`

## LLM prompt

> Read `pr_info/steps/summary.md` (decisions 1 and 3) and this file (`pr_info/steps/step_9.md`), then issue #1576 (Scope → Work groups: Grouper, Header; Acceptance criteria on groups and filters).
> Implement test-first in `tests/hub/core/test_groups.py`, see the tests fail, implement, and run format, pylint, mypy, the fast unit tests and `markers=["hub_ui_integration"]`. That marker includes the 10,000-row scale test, which must keep one top-level node per standalone row. Under `-n auto` the scale test skips its timing bounds, so also run it serially as CI does: `run_pytest_check(markers=["hub_ui_integration"], extra_args=["-n", "0", "--no-cov", "tests/hub/ui/test_scale.py"])`. The 1 s bounds must hold with the real `LINK_INDEX_BUILDERS`, `CONTRIBUTORS` and `GROUPER`.
> Commit once with message `feat(hub): work-group grouper`.

## WHERE

- `src/mcp_coder/hub/core/groups.py`: add `WorkGroupGrouper`; `GROUPER = WorkGroupGrouper()`. Keep `FlatGrouper`: test fixtures use it.
- `tests/hub/core/test_groups.py`

## WHAT

```python
class WorkGroupGrouper:
    """Maps the rows onto the LinkIndex components; header first, groups by best member."""

    def group(self, rows: Sequence[RowView], links: LinkIndex,
              issues: Mapping[IssueKey, IssueData]) -> list[GroupNode]

def _summary(links: LinkIndex, key: IssueKey | None) -> str | None   # "(done/total)" or None
def _label(header: IssueKey | None, issues: Mapping[IssueKey, IssueData]) -> str
    # "#N <title>" when header is set (title from issues, else "#N"); "linked issues" when None
```

## ALGORITHM

```
by_group: dict[GroupKey, list[RowView]] = {}      # insertion order = best member first (rows arrive priority-sorted)
for row in rows: by_group.setdefault(links.components.get(row.key, row.key), []).append(row)
for gk, members in by_group.items():
    header = links.headers.get(gk, gk)
    head = next((r for r in members if r.key == header), None)
    if head: yield GroupNode(gk, head.title, head, [r for r in members if r is not head], _summary(links, head.key))
    else:    yield GroupNode(gk, _label(header, issues), None, members, _summary(links, header))
```

## HOW

- The input rows are already sorted by `priority` (`build_snapshot`). So groups sort by their best member, the header comes first, and members keep priority order without any sort call.
- A clicked column header (R-14) re-sorts inside `HubTreeModel`, unchanged.
- Standalone rows: `components[k] == k` and `headers[k] == k` → `GroupNode(key=row.key, row=row, children=[])`. A plain row; `summary` is set only when the row is an epic with progress.
- Rows outside the graph, e.g. a closed session row: `components.get(k, k)` / `headers.get(k, k)` → plain row.
- Header not a row (view mode Active, header filtered out), several heads or a cycle → label-only node (`row=None`) with every member row as a child.
- One level deep: `children` is a flat list.
- Filters ran before the grouper. A filtered member is absent, and a group with no rows produces no node. The grouper never sees a filter flag.
- `GroupNode.key` is the component's `GroupKey`, never the header key.

## DATA

`list[GroupNode]`. `GroupNode.summary` is `"(done/total)"` or `None`.

## Tests (`tests/hub/core/test_groups.py`, `make_row` rows + hand-built `LinkIndex`)

- `GROUPER` is a `WorkGroupGrouper`. Keep the `FlatGrouper` tests.
- An epic row plus two child rows → one node: the epic as `row`, children in input order, summary `(1/3)`, key = the epic.
- The same group without the epic row (Active scope) → label-only `#N Title`, summary from `progress`, both children.
- `headers[gk] is None` → label `linked issues`, `row is None`.
- A header that is a child (`GroupKey` = smallest member ≠ header) → `node.key == gk`, `node.row.key == header`.
- Group order follows the first row of each group in the input. Interleaved input rows of two groups → two nodes, ordered by their best member.
- Standalone rows → one node each, `children == []`, `summary is None`.
- A filtered-out member (absent from `rows`) → the group keeps the rest. All members absent → no node.
- An epic alone, with progress → a plain row node with its summary.
