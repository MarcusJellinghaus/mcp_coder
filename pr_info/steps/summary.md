# Summary — #1576 Hub: work groups, hold reasons, epic progress and priority

Step F5 of epic #1561. Rows are grouped by epic and "blocked by" chain across repos. Held rows say why. Epics show "(done/total)". Two new view modes show whole groups and what to start next. The default order puts what needs me first.

The issue (#1576) is the requirements source. This plan fixes *how*. Read the issue's Scope, Priority table, Constraints and Acceptance criteria before any step.

## Decisions from plan review (binding for all steps)

These go beyond the issue's "Edits to H1a / H1b code" list. They were agreed in plan review, so do **not** stop on them:

1. `LinkIndex` gets two fields besides the allowed ones:
   - `open_blockers`: contributors cannot see the issue cache, so `hold.py` could not resolve ref states otherwise.
   - `headers`: all graph work stays in the builder; the grouper keeps no graph of its own.
2. `next_in_epic` excludes label-held issues, which makes it a subset of `next_to_pick`.
3. Label-only header text is `#N <title>` when the header issue is not a row, and `linked issues` for several chain heads or a cycle.
4. `epic.py` only adds why-lines; progress goes into `GroupNode.summary` (grouper) and rank 4 reads `links.next_in_epic` (priority).
5. `RowDraft.rank: tuple[int, int] = (0, 0)`. The second number sorts rank 3 by "more blocked first" (`-len(blocking)`).
6. The `updated_at` sentinel stays `""` (None sorts as oldest, no error).

## Architecture / design changes

**Layer 2a — `LinkIndex` (`hub/core/links.py`)** becomes real. `build_work_groups` is the one builder in `LINK_INDEX_BUILDERS`. It runs once per publish, before the row selectors, over `HubSnapshot.issues`.
- Refs are converted at the boundary to a frozen `IssueRef(key, state)`, defined in `links.py`:
  - The key is canonical through `RepoRegistry.canonical_key`, else the raw spelling.
  - The state comes from the cache when the referenced issue is cached, else from the ref.
- Nodes are the open cached issues. Closed cached issues only resolve ref states.
- Edges:
  - parent → child, from the parent's `sub_issues` refs and the child's `parent`;
  - blocker → blocked, from `blocked_by`.
  - Union-find over the nodes gives the components.
- Per-publish dicts:

  | Field | Contents |
  |---|---|
  | `components` | `IssueKey → GroupKey` (retyped from `int`) |
  | `headers` | `GroupKey → IssueKey \| None` (new) |
  | `is_parent` | open epics |
  | `epics` | epic → child keys: ref order, then cached children |
  | `progress` | epic → `(done, total)` (new) |
  | `blocking` | blocker → blocked, inverted from open issues' open-state refs |
  | `open_blockers` | issue → keys of its blockers whose resolved state is open (new) |
  | `next_in_epic`, `next_to_pick` | both start from "ready" = open, not started, no open blocker by count |

**Row selection.**
- `ACTIVE_SELECTOR` also runs in scope `groups`.
- New `group_members` selector (scope `groups`, order 150) picks every open member of each component that has an `active` row. Those extra rows are context rows.
- Two new view modes: Active groups (`groups` + `colours`) and Next tasks in groups (`groups` + `next`).

**Contributors** (orders published for F13):
- `hold` 150 — `LabelHold` / `BlockerHold` reasons, `held`, why-lines.
- `epic` 200 — why-lines.
- `priority` 250 — sets `RowDraft.rank`.

`assess_row` builds `priority = (*draft.rank, updated_at or "", repo.order, number)`.

**Label catalogue.**
- `StatusInfo.failure` and `StatusInfo.session_eligible` (non-empty `vscodeclaude.commands`).
- `LabelCatalogue.ignore_specs` (G4's `ignore_labels_by_name`, built once per publish).

**Grouping.** `WorkGroupGrouper` replaces `FlatGrouper` as `GROUPER`. `FlatGrouper` stays: test fixtures use it.
- It maps the already priority-sorted rows onto `links.components`. Each group's first row is its best member, so it needs no sort.
- The header row goes first. When the header is not a row it builds a label-only node.
- Progress goes into `summary`.
- A standalone row stays `GroupNode(key=row.key, row=row, children=[])`.

**Display.**
- Held marker `⏸ ` prefixed to the Issue cell.
- Hold reasons and "blocks #M, #K" are why-lines (Next Action tooltip).
- `HubTreeModel.index_of` resolves header rows and children correctly when a child's key equals the `GroupKey`.

## Files

Created:
- `src/mcp_coder/hub/core/rows/group_members.py`
- `src/mcp_coder/hub/core/assess/hold.py`
- `src/mcp_coder/hub/core/assess/epic.py`
- `src/mcp_coder/hub/core/assess/priority.py`
- `tests/hub/core/rows/test_group_members.py`
- `tests/hub/core/assess/test_hold.py`
- `tests/hub/core/assess/test_epic.py`
- `tests/hub/core/assess/test_priority.py`
- `tests/hub/ui/test_work_groups.py`

Modified (source):
- `src/mcp_coder/hub/core/labels.py`
- `src/mcp_coder/hub/core/model.py` (`LinkIndex` only)
- `src/mcp_coder/hub/core/links.py`
- `src/mcp_coder/hub/core/rows/__init__.py`
- `src/mcp_coder/hub/core/rows/basic.py`
- `src/mcp_coder/hub/core/view_modes.py`
- `src/mcp_coder/hub/core/assess/__init__.py`
- `src/mcp_coder/hub/core/assess/base.py`
- `src/mcp_coder/hub/core/columns/basic.py`
- `src/mcp_coder/hub/core/groups.py`
- `src/mcp_coder/hub/ui/tree_model.py`

Modified (tests):
- `tests/hub/conftest.py` (`CATALOGUE_CONFIG` ignore labels / commands / failure)
- `tests/hub/core/test_labels.py`
- `tests/hub/core/test_links.py`
- `tests/hub/core/test_view_modes.py`
- `tests/hub/core/rows/test_basic.py`
- `tests/hub/core/assess/test_next_action.py`
- `tests/hub/core/assess/test_base.py`
- `tests/hub/core/columns/test_basic.py`
- `tests/hub/core/test_groups.py`
- `tests/hub/ui/test_tree_model.py`
- possibly `tests/hub/core/test_model.py` (if it pins `LinkIndex`)

Modified (docs):
- `docs/hub/data-model.md` (§1 if needed, §3, §4.4, §4.5, §4.9)
- `docs/hub/data-inventory/holds.md`
- `docs/hub/data-inventory/links.md`
- `docs/hub/data-inventory/work-groups.md`
- `docs/hub/data-inventory/row-view.md`

## Steps

1. Label catalogue: `StatusInfo.failure` / `session_eligible`, `LabelCatalogue.ignore_specs` (+ first-implement check).
2. Links builder, part 1: `IssueRef`, graph, components, group keys, headers, epics, progress.
3. Links builder, part 2: `blocking`, `open_blockers`, `next_in_epic`, `next_to_pick`.
4. Rows and view modes: `ACTIVE_SELECTOR` scopes, `group_members` selector, the two view modes.
5. Hold contributor (`LabelHold`, `BlockerHold`, why-lines).
6. Held marker in the Issue cell.
7. `RowDraft.rank` and priority contributor.
8. Epic contributor (why-lines).
9. `WorkGroupGrouper`.
10. `tree_model.index_of` fix and `hub_ui_integration` tests.
11. Doc fixes.

## Checks per step

Run these before each commit:
- `run_format_code`
- `run_pylint_check`
- `run_mypy_check`
- `run_pytest_check` with `extra_args=["-n", "auto", "-m", "<fast unit marker expression from CLAUDE.md>"]`

Steps 9 and 10 also run `markers=["hub_ui_integration"]`.
