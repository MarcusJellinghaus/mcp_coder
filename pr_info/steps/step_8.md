# Step 8 — Epic contributor (why-lines)

## LLM prompt

> Read `pr_info/steps/summary.md` (decision 4) and this file (`pr_info/steps/step_8.md`), then issue #1576 (Contributors → `epic.py`).
> Implement test-first: write `tests/hub/core/assess/test_epic.py` and update the contributor pin, see them fail, implement, and run format, pylint, mypy and the fast unit tests.
> Commit once with message `feat(hub): epic contributor with progress and next-in-epic lines`.

## WHERE

- `src/mcp_coder/hub/core/assess/epic.py`: new.
- `src/mcp_coder/hub/core/assess/__init__.py`: register `EpicContributor()` between `HoldContributor()` and `PriorityContributor()`.
- `tests/hub/core/assess/test_epic.py` (new), `tests/hub/core/assess/test_next_action.py` (`test_contributor_spec`)

## WHAT

```python
class EpicContributor:
    name = "epic"
    order = 200
    def contribute(self, facts: RowFacts, ctx: AssessContext, draft: RowDraft) -> None
```

## ALGORITHM

```
progress = ctx.links.progress.get(facts.key)
if progress: draft.why.append(f"epic: {progress[0]}/{progress[1]} done")
if facts.key in ctx.links.next_in_epic: draft.why.append("next in epic")
```

## HOW

- Dict and set lookups only: no per-row scans.
- The order (200) is published for F13.
- Progress display in the tree comes from the grouper (`GroupNode.summary`, step 9). Rank 4 comes from `priority.py`, which reads `links.next_in_epic`.

## Tests

- A key with `progress (3, 10)` → why `epic: 3/10 done`.
- A key in `next_in_epic` → `next in epic`.
- Neither → no why-lines.
- `test_contributor_spec`: `status 100, pr_cell 110, attention 120, hold 150, epic 200, priority 250, next_action 300`.
