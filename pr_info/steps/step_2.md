# Step 2 — Links builder, part 1: refs, graph, group keys, headers, epics, progress

## LLM prompt

> Read `pr_info/steps/summary.md` (especially "Decisions from plan review") and this file (`pr_info/steps/step_2.md`), then issue #1576 (Scope → Data, Link index, Work groups → Header).
> Implement test-first: write the table-driven tests in `tests/hub/core/test_links.py`, see them fail, implement, and run format, pylint, mypy and the fast unit tests.
> Commit once with message `feat(hub): link index graph with group keys, headers and epic progress`.

## WHERE

- `src/mcp_coder/hub/core/model.py`: `LinkIndex` only.
- `src/mcp_coder/hub/core/links.py`: `IssueRef`, helpers, `build_work_groups`, registration.
- `tests/hub/core/test_links.py`
- `tests/hub/core/test_model.py`, only if it pins `LinkIndex` fields.

## WHAT

```python
# model.py — LinkIndex (field order: existing first, new appended)
blocking: Mapping[IssueKey, tuple[IssueKey, ...]]           # filled in step 3
epics: Mapping[IssueKey, tuple[IssueKey, ...]]              # epic -> child keys, ordered
is_parent: frozenset[IssueKey]
components: Mapping[IssueKey, GroupKey]                     # RETYPED: open node -> its GroupKey
next_in_epic: frozenset[IssueKey]                           # step 3
next_to_pick: frozenset[IssueKey]                           # step 3
progress: Mapping[IssueKey, tuple[int, int]] = {}           # epic -> (done, total)
headers: Mapping[GroupKey, IssueKey | None] = {}            # header candidate; None = several heads / cycle
open_blockers: Mapping[IssueKey, tuple[IssueKey, ...]] = {} # step 3: blocked issue -> its blockers whose resolved state is open
```

Use `field(default_factory=dict)` for the new mappings, as the existing fields do. `open_blockers` holds keys only: every entry's resolved state is `"open"` by construction, so `model.py` needs no ref type.

```python
# links.py
@dataclass(frozen=True)
class IssueRef:
    """A linked issue: canonical key (raw spelling outside the registry) and resolved state."""
    key: IssueKey
    state: str

def ref_key(registry: RepoRegistry, full_name: str, number: int) -> IssueKey
def resolve_ref(ref: Mapping[str, Any], issues: Mapping[IssueKey, IssueData], registry: RepoRegistry) -> IssueRef
def build_work_groups(links: LinkIndex, issues: Mapping[IssueKey, IssueData],
                      catalogue: LabelCatalogue, registry: RepoRegistry) -> LinkIndex
LINK_INDEX_BUILDERS: list[LinkIndexBuilder] = [build_work_groups]
```

`IssueRefData` is not exported by the shim. Type the ref parameter as `Mapping[str, Any]` (keys `repo_full_name`, `number`, `state`). Do **not** add a shim re-export.

## ALGORITHM

```
nodes = {k for k, i in issues.items() if i["state"] == "open"}
children[p] = [resolve_ref(r).key for r in issues[p].get("sub_issues") or []] for p in nodes
  then append every cached k (open or closed) whose issue.get("parent") -> ref_key(...) == p (not already listed)
  (a parent known only from a child's `parent` is an epic too, if it is a node)
is_parent = {p in nodes with children[p] or (issues[p].get("sub_issues_total") or 0) > 0}
edges = parent->child (both in nodes) + blocker->blocked from blocked_by refs (both in nodes); union-find
per component: epics_in = members ∩ is_parent; key = the one epic if len == 1 else min(members)
header: roots = epics_in without a parent edge inside the component -> min(roots) if roots;
        no parents -> heads = members that block a member and are not blocked by one; exactly 1 -> head;
        single-member component -> the member; otherwise None
progress[p] for p in is_parent = (#closed, #all) over children[p] with state resolved via resolve_ref / cache; only when #all > 0
```

- `ref_key`: `registry.canonical_key(full_name, number) or (full_name, number)`.
- `resolve_ref`: `IssueRef(key, issues[key]["state"] if key in issues else ref["state"])`.
- `children[p]` (`epics`, `is_parent`, `progress`) takes children found via `parent` from cached issues of **any** state, even when the parent's `sub_issues` refs do not list them yet (the refs lag). An open parent whose only link evidence is a closed cached child is therefore an epic, and that child counts as done.
- Edges join nodes only: a closed issue is never a node, an edge end or an inversion source, even when it is in `children[p]`.
- Build the `parent → children` lookups in one pass over `issues` (open and closed), not per parent.
- Children from the sub-issue refs keep their raw key when outside the registry. They count in progress but are never nodes.
- `epics[p] = tuple(children[p])` for every `p` in `is_parent`.
- Union-find is a small dict-based helper inside `links.py`. Sort nothing per row.

## DATA

- `components` has every open node, standalone ones included (`key → key`).
- `headers` has every component's `GroupKey`.

## Tests (`tests/hub/core/test_links.py`)

Build issues with `make_issue(...)` plus the link fields (`sub_issues`, `sub_issues_total`, `parent`, `blocked_by`). Use `make_registry("repo", "other")` and `make_catalogue()`.

- Replace `test_registry_is_empty` with `LINK_INDEX_BUILDERS == [build_work_groups]`. Keep the chaining tests.
- Epic with sub-issues in two repos (`owner/repo`, `owner/other`):
  - one component, key = the epic, header = the epic;
  - `progress` counts a closed cached child and an uncached child via its ref state;
  - an uncached ref whose cached issue is closed resolves to closed (cache wins).
- A closed cached child whose `parent` points to the epic but that is missing from the epic's `sub_issues` refs → counts in `progress` (done and total) and is listed in `epics[epic]`. It is not in `components` and does not join two groups.
- An open parent with no `sub_issues`, `sub_issues_total` 0 and one closed cached child whose `parent` points to it → `is_parent`, `progress == (1, 1)`, singleton component (the child is not a node).
- Epic just linked: `sub_issues_total` 0, no `sub_issues`, child's `parent` set → `is_parent`, child in the same component, `epics` order (refs first, then children found via `parent`).
- `Overview`-labelled issue without sub-issues → not `is_parent`, singleton, no progress.
- Two parents in one component (nested epic) → header is the top-most parent. Two top-level parents joined by a blocked-by edge → header = the smaller key. Key = `min(members)` when there are 2+ epics.
- Blocked-by chain A→B→C without an epic → header A, key `min`. Two heads → header `None`. Cycle → header `None`.
- Group key stability: same membership with a different chain head → same key.
- A closed cached issue between two open issues does not join them, and is not a node.
- A ref into an unconfigured repo, or into a configured repo with no cached issues, splits the chain. A repo spelled in a different case is canonicalised.
