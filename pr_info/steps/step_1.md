# Step 1: `LinkIndex.closed_groups` — the closed-issue → group map

## LLM prompt

Read `pr_info/steps/summary.md` (Behaviour and design sections), then implement
this step only (`pr_info/steps/step_1.md`). Write the tests first, then the
code, then run the project's checks. One commit for this step.

## WHERE

- `src/mcp_coder/hub/core/model.py` — `LinkIndex`
- `src/mcp_coder/hub/core/links.py` — new private helpers, `_children`,
  `build_work_groups`
- `tests/hub/core/test_links_closed.py` — new
- `tests/hub/core/test_model.py` — field count
- `tests/hub/core/test_links.py` — `test_builder_replaces_stale_fields`

## WHAT

`model.py`, add as the last field of `LinkIndex`:

```python
closed_groups: Mapping[IssueKey, GroupKey] = field(default_factory=dict)
```

Docstring addition: "``closed_groups`` maps every closed cached issue to the
group its row joins (parent, else a direct blocked-by link to an open issue,
else its own key); closed issues are never in ``components``."

`links.py`, new helpers:

```python
def _parent_key(issue: IssueData, registry: RepoRegistry) -> IssueKey | None:
    """Return the issue's ``parent`` in the registry's spelling; ``None`` without one."""

def _closed_links(
    issues: Mapping[IssueKey, IssueData],
    open_keys: Sequence[IssueKey],
    nodes: frozenset[IssueKey],
    registry: RepoRegistry,
) -> dict[IssueKey, IssueKey]:
    """Return each closed cached issue's smallest open cached issue linked by blocked-by, either direction."""

def _loop_members(
    issues: Mapping[IssueKey, IssueData],
    parent_of: Mapping[IssueKey, IssueKey],
) -> frozenset[IssueKey]:
    """Return the cached issues on a ``parent`` loop, open or closed."""

def _closed_groups(
    issues: Mapping[IssueKey, IssueData],
    nodes: frozenset[IssueKey],
    components: Mapping[IssueKey, GroupKey],
    parent_of: Mapping[IssueKey, IssueKey],
    linked: Mapping[IssueKey, IssueKey],
) -> dict[IssueKey, GroupKey]:
    """Return the group of every closed cached issue (rules in the docstring)."""
```

`_children`: replace its inline `parent` → `ref_key` lines with `_parent_key`;
behaviour unchanged.

## HOW

In `build_work_groups`, after `components, headers = _groups(...)`:

```python
parent_of = {key: p for key, issue in issues.items() if (p := _parent_key(issue, registry))}
closed_groups = _closed_groups(
    issues, nodes, components, parent_of, _closed_links(issues, open_keys, nodes, registry)
)
```

and pass `closed_groups=closed_groups` to `dataclasses.replace` (every field
replaced). Update the `build_work_groups` docstring: nodes are still the open
cached issues; closed cached issues resolve ref states and get a group in
`closed_groups` by the four rules.

## ALGORITHM

`_closed_links`: for each open key, each `blocked_by` ref whose key is cached
and not in `nodes` → link(closed=ref key, open=key). For each cached key not in
`nodes`, each own `blocked_by` ref whose key is in `nodes` → link(closed=key,
open=ref key). `link` keeps `min(existing, new)`.

`_loop_members`: one pass over the cached issues. Follow `parent_of` from each
unvisited issue, keeping the current path; stop at a missing or uncached
parent or at an issue visited earlier. Reaching an issue on the current path
marks that issue and every later one on the path as loop members. Every issue
is followed once, so the pass is linear, and the set does not depend on issue
order. A `seen` set inside the per-issue walk can't do this job: a loop that
closes through an open issue (closed 1 `parent=2`, open 2 `parent=1`) reaches
the open parent, and so rule 1, before the walk comes back to 1.

`_closed_groups`:

```
parents = frozenset(parent_of.values())          # issues that are someone's parent
loops = _loop_members(issues, parent_of)
fallback(k) = k if k in parents else components[linked[k]] if k in linked else k
resolve(start):
  if start in loops: return fallback(start)                    # loop: skip rules 1 and 2
  key = start
  loop: p = parent_of.get(key)
    if p is None or p not in issues: return fallback(key)     # rules 3/4
    if p in loops and p not in nodes: return p                  # closed loop member: own key
    if p in nodes: return components[p]                         # rule 1
    key = p                                                     # rule 2
return {k: resolve(k) for k in issues if k not in nodes}
```

Add a comment at the loop checks: a loop member skips rules 1 and 2 and, being
a parent, rule 3, so it keeps its own key; an issue hanging off a loop takes
the group of the first loop member it reaches (its own key when closed, its
work group when open). A walk from an issue off a loop ends at the latest
when it enters a loop, so it needs no `seen` set.

## DATA

`LinkIndex.closed_groups`: `{closed IssueKey: GroupKey}`, one entry per closed
cached issue. No other field changes content.

## TESTS

New `tests/hub/core/test_links_closed.py`, using the `build` style of
`test_links.py` (`make_linked_issue as issue`, `make_ref as ref`,
`make_catalogue()`, `make_registry("repo", "other")`). One parametrized test
`(issues, expected entries of closed_groups)`, ids:

- `open_parent`: open epic 1, closed 2 with `parent=1` → `2 → 1`
- `closed_parent_open_epic_above`: open 1, closed 2 `parent=1`, closed 3
  `parent=2` → `2 → 1`, `3 → 1`
- `closed_epic`: closed 10, closed 11 and 12 `parent=10` → all `→ 10`
- `closed_epic_with_blocked_by`: as `closed_epic`, 10 `blocked_by=[ref(20)]`,
  open 20 → all `→ 10`
- `uncached_parent_blocked_by`: closed 2 `parent=(R, 99)` (not cached),
  `blocked_by=[ref(5)]`, open 5 → `2 → 5`
- `uncached_parent_no_link`: closed 2 `parent=(R, 99)` → `2 → 2`
- `blocked_by_own`: closed 2 `blocked_by=[ref(5)]`, open 5 → `2 → 5`
- `blocked_by_from_open`: open 5 `blocked_by=[ref(2, "closed")]`, closed 2 →
  `2 → 5`
- `several_matches`: issues in this order: open 7, open epic 9, open 5
  `parent=9`, closed 2; open 7 and open 5 both `blocked_by=[ref(2, "closed")]`
  → `2 → 9` (the smallest linked key 5 wins, its group is 9; the smallest
  group key would give 7, and so would the first link found)
- `no_link`: closed 2 → `2 → 2`
- `parent_other_case`: open 1, closed 2 `parent=("Owner/Repo", 1)` → `2 → 1`

Separate tests:

- parent loop: closed 1 `parent=2`, closed 2 `parent=1`, closed 3 `parent=2`,
  1 also `blocked_by=[ref(9)]` with open 9 → `{1: 1, 2: 2, 3: 2}`; built once
  in this order and once reversed, same result.
- parent loop through an open issue: closed 1 `parent=2`, open 2 `parent=1`,
  closed 3 `parent=1`, 1 also `blocked_by=[ref(9)]` with open 9 →
  `{1: 1, 3: 1}` (1 skips rule 1 although its parent 2 is open, and skips
  rule 3 as a parent; 3 takes the group 1 resolves to); built once in this
  order and once reversed, same result.
- existing fields unchanged: an index built with closed issues covering the
  rules has no closed key in `components`, `headers`, `blocking`,
  `open_blockers`, `work_order` (run `build_work_order` too) or
  `next_to_pick`; `epics` / `progress` as before (closed children listed and
  counted).

Changes:

- `tests/hub/core/test_model.py`: `len(dataclasses.fields(LinkIndex)) == 11`.
- `tests/hub/core/test_links.py::test_builder_replaces_stale_fields`: start
  with `closed_groups={(R, 9): (R, 9)}`; assert `not links.closed_groups`.

Slow or integration tests: none.
