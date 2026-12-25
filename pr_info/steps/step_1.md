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

`_closed_groups`:

```
parents = frozenset(parent_of.values())          # issues that are someone's parent
fallback(k) = k if k in parents else components[linked[k]] if k in linked else k
resolve(start): seen = {start}; key = start
  loop: p = parent_of.get(key)
    if p is None or p not in issues: return fallback(key)     # rules 3/4
    if p in nodes: return components[p]                         # rule 1
    if p in seen: return p                                      # parent loop → own key
    seen.add(p); key = p                                        # rule 2
return {k: resolve(k) for k in issues if k not in nodes}
```

Add a comment at the loop return: a loop member walks back to itself, and an
issue hanging off a loop stops at the first loop member, which keeps its own
key (it is a parent, so rule 3 does not apply to it).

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
- `several_matches`: open epic 4 with open 5 `parent=4`; open 5 and open 7 both
  `blocked_by=[ref(2, "closed")]`; closed 2 → `2 → 4` (smallest key 5 wins,
  its group is 4)
- `no_link`: closed 2 → `2 → 2`
- `parent_other_case`: open 1, closed 2 `parent=("Owner/Repo", 1)` → `2 → 1`

Separate tests:

- parent loop: closed 1 `parent=2`, closed 2 `parent=1`, closed 3 `parent=2`,
  1 also `blocked_by=[ref(9)]` with open 9 → `{1: 1, 2: 2, 3: 2}`; built once
  in this order and once reversed, same result.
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
