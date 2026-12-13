# Step 2 — Nesting helper `nest_group`

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_2.md`) only. Write the
tests first, then the module. Qt-free, no imports from `hub/ui`. One commit.

## WHERE

- New `src/mcp_coder/hub/core/nesting.py`
- New `tests/hub/core/test_nesting.py`

## WHAT

```python
@dataclass(frozen=True)
class NestedMember:
    """One work-group member in sub-issue display order."""

    key: IssueKey
    depth: int
    """0 for a member without a parent in the group."""
    parent: IssueKey | None
    """The member's parent inside the group; ``None`` at depth 0."""


def nest_group(
    members: Sequence[IssueKey],
    links: LinkIndex,
    issues: Mapping[IssueKey, IssueData],
) -> list[NestedMember]:
    """Return every member once: parent before its children, each level by work order."""
```

Module docstring: shared with #1818's tree (Decision 7 of #1821); reads `LinkIndex`, never `GroupNode`.

## HOW

- Parent → children from `links.epics`, filtered to `members`; only members in `links.is_parent` are
  parents.
- A child listed under several parents: the parent whose key matches the child's `parent` field
  (`issues[child].get("parent")`: `{"repo", "number"}`, repo compared with `casefold()`), else the
  smallest parent key. No `RepoRegistry` needed.
- Rank of a member = smallest `links.work_order[k].position` over the member and its descendants;
  `math.inf` when none. Siblings and roots sort by `(rank, key)`.
- Loop guard: a `visited` set in the walk. Members never reached from a root (a parent loop) are walked
  afterwards as extra roots, in the same sort order.

## ALGORITHM

```
candidates[c] = [p for p in sorted(parents) if c in epics[p] and c in member_set and c != p]
chosen[c] = match of issues[c]["parent"] among candidates[c], else min(candidates[c])
children[p] = [c for c in members if chosen.get(c) == p]; rank(k) memoised with a guard
walk(k, depth, parent): skip if visited; emit; walk children sorted by (rank, key) at depth+1
by_rank = key (rank(k), k)
for root in sorted(members without chosen parent, by_rank) then sorted(unvisited, by_rank): walk(root, 0, None)
```

## DATA

`list[NestedMember]` covering every member exactly once.

## Tests (write first)

Build links with `build_links([build_work_groups, build_work_order], ...)` and the
`tests/hub/builders` helpers (`make_linked_issue`, `make_ref`, `make_catalogue`, `make_registry`):

- epic → sub-epic → tasks gives depths 0, 1, 2 with parent before children.
- within one level, a blocked sibling comes after its blocker (work-order position).
- a parent ranks by its best descendant: a sub-epic holding the startable task comes before an
  unblocked-but-later sibling.
- a member linked only by blocked-by sits at depth 0.
- child listed under two parents: its `parent` field wins (also with a differently cased repo name);
  without a matching `parent` field the smallest parent key wins.
- a parent loop (A child of B, B child of A, via `parent` / `sub_issues`) returns each member once,
  no recursion error.
