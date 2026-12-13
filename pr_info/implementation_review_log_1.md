# review-implementation review log 1

## Round 1 — 2026-12-13

**Findings**:

src/mcp_coder/hub/core/groups.py:217 — low — The `_label` docstring still says it returns "`#N <title>` of a header that is not a row". It now labels every node that has children, at any depth, including nodes that have their own row (`_TreeBuilder._build`, `group_node`).
docs/hub/architecture.md:78 — low — The "Work groups" bullet is listed in issue item 10 but was not updated. It still only says the grouper maps rows onto the components. It should also say that members nest under their sub-issue parent and that each level is ordered startable first.

**Decisions**:

tasks

- Update the `_label` docstring at src/mcp_coder/hub/core/groups.py:217. It should say the function returns the `#N <title>` label for any node that has children, at any depth, including nodes that also have their own row (as `_TreeBuilder._build` and `group_node` use it). It should no longer say it labels only a header that is not a row.
- Update the "Work groups" bullet in docs/hub/architecture.md:78 to meet issue item 10. Keep the existing point that the grouper maps rows onto the components. Add that members nest under their sub-issue parent to any depth, and that each level is ordered with startable items first.

**Changes**:

applied
applied
applied

## Round 2 — 2026-12-13

**Findings**:

docs/hub/architecture.md:79 — low — The PR rows bullet still says `with_header_attention` sets each node's attention "from its non-context children". The code now does this for every node with children, at any depth, over all non-context descendant rows (Decision 9). Change the wording to "descendant rows", as the §4.11 `groups` row in data-model.md now reads.
docs/hub/data-inventory/work-groups.md:19 — low — The `GroupNode.attention` row still says "worst attention level of the group's non-context children", "children only" and "tint of a label-only header". It should say: non-context descendant rows, computed for every node with children at any depth, and shown as the tint of label-only nodes at any depth. Issue item 10 lists this file.

**Decisions**:

tasks

- In docs/hub/architecture.md:79, edit the PR rows bullet. It should say `with_header_attention` sets the attention of every node with children, at any depth, from all of that node's non-context descendant rows. Use the same wording as the §4.11 `groups` row in data-model.md.
- In docs/hub/data-inventory/work-groups.md:19, update the `GroupNode.attention` row. It should say the value is the worst attention level of the node's non-context descendant rows, that it is computed for every node with children at any depth, and that it is shown as the tint of label-only nodes at any depth. Remove the 'children only' and 'label-only header' wording.

**Changes**:

applied
applied
applied

## Round 3 — 2026-12-13

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
