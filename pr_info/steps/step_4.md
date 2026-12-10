# Step 4 — Kept-row display: contributor (attention, rank) and dimming

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_4.md` only (steps 1–3 are done: the `kept_merged` selector and `is_kept_merged` exist).
> Follow TDD: write the tests first, then the code. Run the code quality checks from `.claude/CLAUDE.md` (mypy, ruff, the targeted pytest run with the unit marker filter), format, and make exactly one commit.

## WHERE

- New: `src/mcp_coder/hub/core/assess/kept_merged.py`
- `src/mcp_coder/hub/core/assess/__init__.py` (append to `CONTRIBUTORS`)
- `src/mcp_coder/hub/core/view_modes.py` (`is_dimmed`)
- New: `tests/hub/core/assess/test_kept_merged.py`
- `tests/hub/core/assess/test_next_action.py` (`test_contributor_spec` pin)
- `tests/hub/core/test_view_modes.py`

## WHAT

```python
# assess/kept_merged.py
KEPT_RANK = (6, 0)
"""After every rank of ``priority.rank_of`` (1–5)."""

def is_kept_closed(draft: RowDraft, facts: RowFacts) -> bool:
    """Return whether the row is a closed context row, i.e. kept by ``kept_merged``.

    Every selector except ``active`` picks open issues only, so a closed
    context row can only come from ``kept_merged``.
    """

class KeptMergedContributor:
    """Resets attention and ranks kept merged rows last."""
    name = "kept_merged"
    order = 300   # after every attention raise on context rows and after priority (250)
    def contribute(self, facts: RowFacts, ctx: AssessContext, draft: RowDraft) -> None: ...

# view_modes.py
def is_dimmed(row: RowView, mode: ViewMode, links: LinkIndex) -> bool:
    # new first check: kept merged rows are dimmed in every mode
```

## HOW

- Append `KeptMergedContributor()` **last** to `CONTRIBUTORS`. The indices 0–12 and `max(order) == NextActionContributor.order` (330) stay true.
- `view_modes.py` imports `is_kept_merged` from `.rows.merged`.
- Update the `is_dimmed` docstring: kept merged rows are always dimmed.
- Next Action needs no change: kept rows are context rows, and `next_action` already skips those.

## ALGORITHM

```
is_kept_closed: issue = facts.issue.value
                return draft.context and issue is not None and issue["state"] == "closed"
contribute:     if not is_kept_closed(draft, facts): return
                draft.attention = Attention.NONE; draft.attention_reasons.clear(); draft.rank = KEPT_RANK
is_dimmed:      if is_kept_merged(row): return True   # then the existing highlight rules
```

## DATA

- The kept `RowView` has `attention=Attention.NONE`, `attention_reasons=()`, `priority[0:2] == (6, 0)`, `next_action == ""` and `dimmed=True`.

## Tests (write first)

- `test_kept_merged.py`:
  - **Kept row:** `assess_row` with all `CONTRIBUTORS`, `selected_by=("kept_merged",)` and a closed issue whose labels raise attention (e.g. a failure status `status-06f`, or 2+ status labels). Expect `Attention.NONE`, no reasons, `priority[:2] == (6, 0)`, and an empty next action.
  - **Session row:** a closed row picked by `active` (`selected_by=("active",)`) is unchanged by the contributor.
  - **Open context row:** an open context row (`selected_by=("all_open",)`) keeps its attention and rank.
  - **Sorting:** a kept row assigned to me at `status-01` sorts after a rank-5 row.
- `test_next_action.py`: append `("kept_merged", 300)` to the expected spec list and assert `isinstance(CONTRIBUTORS[13], KeptMergedContributor)`.
- `test_view_modes.py`: a row with `selected_by=("kept_merged",)` is dimmed under each of `ACTIVE`, `ACTIVE_GROUPS`, `NEXT_IN_GROUPS` and `ALL`. A row with `("active", "kept_merged")` follows the normal rules.
