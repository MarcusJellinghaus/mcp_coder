# Step 3 — Drop `⇢` / `⇠` from `RelationsContributor`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_3.md`
> (issue #1819). Write the tests first, then the code. Delete code, keep the
> relations plumbing. One commit.

## Precondition

`src/mcp_coder/hub/core/assess/relations.py` still defines `SUB_ISSUE_OF`.
If it does not (#1818 landed first and removed `↳`), write one line to
`pr_info/.blocked.txt` and stop.

## WHERE

- `src/mcp_coder/hub/core/assess/relations.py`
- Tests: `tests/hub/core/assess/test_relations.py`,
  `tests/hub/ui/test_tree_model_roles.py`

## WHAT

```python
SUB_ISSUE_OF = "↳"          # BLOCKED_BY and BLOCKS removed

class RelationsContributor:  # name "relations", order 160 unchanged
    def contribute(self, facts, ctx, draft) -> None:  # parents only
```

Module and class docstrings: only `↳` (sub-issue of) for a parent in the same
`LinkIndex.components` group; blockers are not relations.

## HOW

- Remove the `blockers` / `blocked` reads (`links.open_blockers`,
  `links.blocking`) and their `Relation` comprehensions.
- Keep `Relation`, `RELATIONS`, `short_ref` import; `render.relation_parts`,
  `RowView.relation_prefix` / `relation_lines` and
  `tree_model._shows_relations` stay untouched.

## ALGORITHM

```
group = links.components.get(key); return if None
parents = [p for p, kids in links.epics.items() if key in kids and same group]
relations = tuple(Relation(SUB_ISSUE_OF, p, f"↳ sub-issue of {short_ref(key, p)}") for p in parents)
if relations: draft.set_cell(RELATIONS, relations)
```

## DATA

`RELATIONS` cell: `tuple[Relation, ...]` with `symbol == "↳"` only, or no cell.

## Tests (write first)

- `test_relations.py`: keep `test_contributor_spec`,
  `test_sub_issue_in_the_same_component`,
  `test_row_outside_any_component_gives_nothing`. Replace the blocker / blocks
  tests with one test: a row in the same group with `open_blockers` and
  `blocking` to group members (and no parent) gets no `RELATIONS` cell. Drop
  constants that become unused.
- `test_tree_model_roles.py`: `_relations_row` holds only the `↳` relation;
  `test_group_child_title_shows_relation_symbols` expects `"↳ Issue 2"` and the
  tooltip `"↳ sub-issue of #1\nIssue 2"`.
- `tests/hub/core/test_render.py` stays as is (generic plumbing with sample
  data).
