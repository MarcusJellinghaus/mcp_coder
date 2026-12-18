# Step 3 — Done rows and `DONE_TITLES` (core payload)

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement **Step 3** from `pr_info/steps/step_3.md`: the payload lists the closed sub-issues of the group's open epics as done items, with titles from the cache or from a title map. Write the tests first, then the implementation. One commit.

## WHERE

- `src/mcp_coder/hub/core/dependency_chart.py`
- `tests/hub/core/test_dependency_chart.py`

## WHAT

```python
DONE_TITLES: dict[IssueKey, str] = {}
"""Titles of closed sub-issues, filled by the chart action; lives for the process.

Writers merge with one ``dict.update``; readers only call ``.get``.
"""

def _done_children(epic: IssueKey, issues: Mapping[IssueKey, IssueData],
                   links: LinkIndex, member_set: frozenset[IssueKey]) -> list[IssueKey]:
    """Return the epic's closed children by number; none when its ``sub_issues`` is None."""

def chart_payload(snapshot, anchors, catalogue,
                  titles: Mapping[IssueKey, str] | None = None) -> ChartPayload | None:
```

## HOW

- `titles` defaults to `{}`, so existing callers and tests are unchanged. The action and the dialog pass `DONE_TITLES` from step 4 (action) / step 7 (dialog `on_snapshot`) on.
- Open epics of the group: members in `links.is_parent`.
- Done rows go into the order list from step 1 with `_insert_after_subtree(order, epic, child)`, after the open members are placed. A child listed under two epics goes under the first epic in row order only.
- Done items stay out of `ChartPayload.members`, `edges`, `cycles`, `unplaced` and the step / slack / critical-path computation.

## ALGORITHM

```
refs = issues[epic].get("sub_issues");  if refs is None: return []
ref_state = {(r["repo_full_name"].casefold(), r["number"]): r["state"] for r in refs}
for child in links.epics.get(epic, ()):  if child in member_set: continue
    state = issues[child]["state"] if child in issues else ref_state.get((child[0].casefold(), child[1]))
    if state == "closed": keep child
return sorted(kept, key=lambda k: k[1])
```

Done item fields:

| Field | Value |
|---|---|
| `title` | `issues[k]["title"]` if cached, else `titles.get(k, "")` |
| `url` | the cached URL, else `f"https://github.com/{k[0]}/issues/{k[1]}"` |
| `ref` | `short_ref(origin, k)` |
| `status`, `status_chip` | `_status_cell(None, issue, catalogue)` if cached, else `("", None)` |
| `state` | `"done"` |
| `done` | `True` |
| `is_parent` | `False` |
| `step`, `last_step`, `path`, `slack`, `blocks_count` | `0` |
| `on_critical_path`, `in_cycle` | `False` |
| `outside` | `()` |
| `reason`, `progress` | `""` |

## DATA

`payload.items` contains done items right after their epic's open subtree. `payload.members` is unchanged.

## Tests (write first)

1. Epic with `sub_issues=[ref(R,1), ref(R,2), ref(R,7,"closed"), ref(R,5,"closed")]`: done items `#5`, `#7` (by number) at epic depth + 1, after the open children. They have `done=True`, `state="done"`, step 0, and they are not in `members`.
2. A cached closed child takes its cached title and status. An uncached one takes `titles[key]` when given, else `""`.
3. An epic without `sub_issues` (None) gives no done items.
4. A done child doesn't change `steps`, the slack or the critical path of the open items.
