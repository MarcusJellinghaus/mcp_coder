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
