# Step 2 — Severity order, counts, short words, good news only when nothing is bad

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md`.
> Write the tests first, then the code. Keep the change to what this step
> lists. One commit for the step.

## WHERE

- `src/mcp_coder/hub/core/assess/pr_cell.py`
- `src/mcp_coder/hub/core/columns/pr.py`
- Tests: new `tests/hub/core/assess/test_pr_cell_order.py`; update
  expectations in `tests/hub/core/assess/test_pr_cell.py`,
  `tests/hub/core/assess/test_pr_cell_memory.py`,
  `tests/hub/core/columns/test_pr.py`, `tests/hub/ui/test_pr_column.py`,
  `tests/hub/core/test_pr_rows.py` (flag tuples / order only)

## WHAT

```python
@dataclass(frozen=True)
class PrFlag:
    text: str          # stable filter value (today's names)
    source: str        # tooltip
    label: str = ""    # cell text; "" = text

    @property
    def shown(self) -> str:
        return self.label or self.text

GOOD_NEWS: frozenset[str] = frozenset({"CI passed", "approved"})

def shown_flags(flags: Sequence[PrFlag]) -> tuple[PrFlag, ...]:
    """Drop GOOD_NEWS while any flag other than GOOD_NEWS and "merged" is present."""

def _counted(count: int, one: str, many: str) -> str:
    """Return "<count> <one|many>"."""
```

`_count_flag(text, count, source, one, many)` gains the label nouns.

## HOW

- `health_flags(health)` builds the list in this order (texts unchanged; label
  in brackets where it differs):
  1. `untrusted PR author`, 2. `untrusted feedback`,
  3. `merge conflict` [`conflict`], 4. `CI failing`,
  5. `code-scanning alerts` [`N alert`/`N alerts`],
  6. `changes requested` [`N changes requested`],
  7. `unresolved threads` [`N thread`/`N threads`],
  8. `comments` [`N comment`/`N comments`],
  9. `behind base`, 10. `blocked`, 11. `unstable`, 12. `draft`,
  13. `CI running`, 14. `mergeability pending`,
  15. `CI passed`, 16. `approved`.
  Restructure `_ci_flags` / `_state_flags` / `_review_flags` as needed so the
  list is appended in that order; keep the existing visibility rules (draft
  hides `behind base` / `blocked` / `unstable`; the CI-busy rule is removed in
  step 3, not here).
- `PrCellContributor`: label flags (`merge failed` / `merged`) go **first**:
  `flags=tuple(label_flags + health_flags(health))`; the no-PR branch builds
  `label_flags + [CI failing] + [CI running]`.
- `columns/pr.py` `_text`: `", ".join(flag.shown for flag in shown_flags(cell.flags))`.
  `_tooltip` and `_filter_values` stay on `flag.text` and every flag.
- `CI_FAILING` / `CI_RUNNING` texts and every `flag.text` match elsewhere
  (`open_pr.py`, `next_action._waiting_why`, `diagnostics.py`) stay as they are.

## ALGORITHM

```
def shown_flags(flags):
    bad = any(f.text not in GOOD_NEWS and f.text != "merged" for f in flags)
    return tuple(f for f in flags if not (bad and f.text in GOOD_NEWS))

def _counted(count, one, many):
    return f"{count} {one if count == 1 else many}"
```

## DATA

- `PrCell.flags`: every flag, severity order; cell text = `shown_flags` of it.
- Example cell texts: `#7 · 2 threads, behind base`; `#7 · CI passed, approved`;
  `#7 · merged, CI passed` (merged alone does not hide good news).

## Tests (write first)

`test_pr_cell_order.py`:
- full order with every flag present (texts in the list above, label flags first);
- labels: `conflict`, `1 alert` / `2 alerts`, `1 thread` / `3 threads`,
  `1 comment` / `2 comments`, `2 changes requested`;
- `shown_flags`: green + approved keeps both; any bad flag (`behind base`,
  `draft`, `CI running`, `mergeability pending`, threads) drops both;
  `merged` alone keeps them;
- column `_text` acceptance: passing CI + `behind` + 2 trusted threads →
  `"#N · 2 threads, behind base"`; all green + approved → `"#N · CI passed, approved"`;
- tooltip still lists `CI passed: …` while the cell text hides it;
  filter values still contain `CI passed` and `merge conflict`.

Update the existing order/tuple expectations in the files listed under WHERE.
