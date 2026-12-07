# Step 7 — `RowDraft.rank` and the priority contributor

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_7.md`), then issue #1576 (Priority (D-12) table and ties; Contributors → `priority.py`).
> Implement test-first: write `tests/hub/core/assess/test_priority.py` and update the pins in `test_base.py` / `test_next_action.py`, see them fail, implement, and run format, pylint, mypy and the fast unit tests.
> Commit once with message `feat(hub): priority ranks for the default order`.

## WHERE

- `src/mcp_coder/hub/core/assess/base.py`: `RowDraft.rank`, `assess_row` priority.
- `src/mcp_coder/hub/core/assess/priority.py`: new.
- `src/mcp_coder/hub/core/assess/__init__.py`: register `PriorityContributor()` after `HoldContributor()`.
- `tests/hub/core/assess/test_priority.py` (new), `tests/hub/core/assess/test_base.py`, `tests/hub/core/assess/test_next_action.py`

## WHAT

```python
# base.py
@dataclass
class RowDraft:
    ...
    rank: tuple[int, int] = (0, 0)   # (priority rank, tie-break within the rank); 0 = unranked

# assess_row:
priority=(*draft.rank, issue["updated_at"] or "", facts.repo.order, issue["number"])

# priority.py
def rank_of(facts: RowFacts, ctx: AssessContext, draft: RowDraft) -> tuple[int, int]

class PriorityContributor:
    name = "priority"
    order = 250
    def contribute(self, facts, ctx, draft) -> None:   # draft.rank = rank_of(...)
```

## ALGORITHM (`rank_of`, first match wins)

```
status, issue, key = draft.status, facts.issue.value, facts.key
no_ignore = not ignore_reasons(issue["labels"], False, ctx.labels.ignore_labels)
if status and status.session_eligible and not status.failure and draft.assignment == "me"
   and not draft.held and no_ignore: return (1, 0)
if status and status.failure: return (2, 0)
if issue["state"] == "open" and (blocked := ctx.links.blocking.get(key)): return (3, -len(blocked))
if key in ctx.links.next_in_epic: return (4, 0)
return (5, 0)
```

## HOW

- Runs on context rows too, so groups sort by every member.
- Ties: oldest `updated_at` first; `""` is the fixed sentinel for `None` and sorts as oldest. Then repo config order, then number. This already holds through `assess_row`.
- `build_snapshot` sorts rows by `priority`, unchanged.
- No "Sort: priority" control.

## DATA

`RowView.priority = (rank, tiebreak, updated_at | "", repo.order, number)`.

## Tests

`test_priority.py`, table-driven over (labels, assignees, held, links) → expected rank:
- `status-01` assigned to me → 1.
- `status-04` assigned to me → 1; assigned to other → 5; unassigned → 5.
- `status-04` assigned to me with `wait` → not 1.
- An `Epic` issue with `status-01` assigned to me (like #1561) that is `is_parent`, so not held → still not 1, because it carries an ignore label.
- `status-04` assigned to me, natively blocked (held) → not 1.
- Failure status → 2.
- `blocking` of 2 → `(3, -2)`, ahead of `blocking` of 1 → `(3, -1)`.
- `key in next_in_epic` → 4.
- `status-02` (bot) → 5.
- A status without commands → not 1. Use `make_catalogue()`, whose statuses without `vscodeclaude.commands` stand in for "merged" / "pr-created".

Through `assess_row`:
- The priority tuple includes the rank.
- Two rows with `updated_at=None` and a valid date sort without error. `None` sorts first within the same rank.

`test_base.py`: pins become `(0, 0, "2026-03-04T05:06:07Z", 1, 42)` and `(0, 0, "", 0, 7)`. That is the default rank without the contributor.

`test_next_action.py` `test_contributor_spec`: add `("priority", 250)` after hold.
