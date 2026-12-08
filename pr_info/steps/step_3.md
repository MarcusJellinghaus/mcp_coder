# Step 3 — Relation symbols in the Title of group children

## LLM prompt
Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_3.md`) only. Write the tests first, then the code. Run every check in the summary's "Checks" section, including the `hub_ui_integration` run, and fix failures. One commit.

## WHERE
- New `src/mcp_coder/hub/core/assess/relations.py`; register in `src/mcp_coder/hub/core/assess/__init__.py` (`CONTRIBUTORS`, after `HoldContributor`)
- `src/mcp_coder/hub/ui/tree_model.py`
- Tests: new `tests/hub/core/assess/test_relations.py`; `tests/hub/ui/test_tree_model_roles.py`

## WHAT
```python
@dataclass(frozen=True)
class Relation:
    symbol: str          # "↳" | "⇢" | "⇠"
    other: IssueKey
    text: str            # e.g. "↳ sub-issue of #1647"

RELATIONS: CellKey[tuple[Relation, ...]] = CellKey("relations")

class RelationsContributor:
    name = "relations"; order = 160
    def contribute(self, facts: RowFacts, ctx: AssessContext, draft: RowDraft) -> None: ...
```
- `tree_model.py`: `_relations(row: RowView) -> tuple[Relation, ...]` and Title display / tooltip composition.

## HOW
- Contributor reads `ctx.links.components`, `ctx.links.epics` (parent → children, so inverted here), `ctx.links.open_blockers`, `ctx.links.blocking`; writes the cell only when non-empty.
- `HubTreeModel.data`: for a **child** index (`parent_group is not None`) whose group key is not `FAVOURITES_KEY` and `spec.id == "title"`:
  - DisplayRole: `"".join(r.symbol for r in rels) + " " + text` when relations exist.
  - ToolTipRole: relation texts, then the spec tooltip.
- Sort keys unchanged.

## ALGORITHM
```
group = links.components.get(key); if group is None: return
same = lambda k: links.components.get(k) == group
parents = [p for p, kids in links.epics.items() if key in kids and same(p)]
blockers = [b for b in links.open_blockers.get(key, ()) if same(b)]
blocks = [b for b in links.blocking.get(key, ()) if same(b)]
rels = ↳ per parent, ⇢ per blocker, ⇠ per blocked → draft.set_cell(RELATIONS, tuple(rels))
```
Reference text: `#N` when the other issue is in the same repo, else `issue_ref_text(other)` (from `assess/hold.py`).

## DATA
`RELATIONS` value: tuple of `Relation`, order ↳, ⇢, ⇠.

## Tests
- Contributor: sub-issue in same component → `↳`; blocker in another component → none; uncached blocker → none; blocks → `⇠`; several apply.
- Model: child row shows `↳⇢ Title`; same row under `FAVOURITES_KEY` shows plain title; top-level row shows plain title; tooltip lists the relation texts.

## Commit
`feat(hub): relation symbols for group children`
