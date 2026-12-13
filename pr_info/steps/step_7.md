# Step 7 — Red tint for PR rows without an issue

Change 7 of the issue. See `pr_info/steps/summary.md`, section
"6. PR-row tint".

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_7.md`).
> Implement only this step, test first: PR rows (`kind == "pr"`) with a merge
> conflict or failing CI turn red with a reason text of their own; untrusted
> stays dark red; behind gets no tint. Reuse the problem list of
> `assess/attention.py` by making `_automated_problems` public. Run the
> project's checks for the changed modules and commit once.

## WHERE

- `src/mcp_coder/hub/core/assess/attention.py`
- `src/mcp_coder/hub/core/pr_rows.py`
- Tests: `tests/hub/core/test_pr_rows.py` (and
  `tests/hub/core/assess/test_attention.py` if it references
  `_automated_problems`)

## WHAT

`attention.py`: rename `_automated_problems` → `automated_problems`
(use `rename_symbol`); behaviour unchanged.

`pr_rows.py`:

```python
PR_ROW_RED_REASON = "no issue, so no bot fixes it"
"""Why a PR row without an issue is red: no coordinator acts on it."""

def _attention(data: PrRowData) -> tuple[Attention, tuple[str, ...]]:
    """Return a PR row's attention: dark red for untrusted, red for a conflict or failing CI."""
```

## HOW

`_row` already calls `_attention(data)`; no other caller changes. Drafts
follow the same rule (no exception). `notify.py` needs no change: non-context
rows at red or above already count for the tray and group headers.

## ALGORITHM

```
if data.health is None: return NONE, ()
reasons = list(untrusted_reasons(health)); level = DARK_RED if reasons else NONE
if problems := automated_problems(health):
    reasons.append(f"PR #{health.pr_number}: {', '.join(problems)} — {PR_ROW_RED_REASON}")
    level = max(level, RED)
return level, tuple(reasons)
```

## DATA

`(Attention, tuple[str, ...])`, as today.

## Tests (write first)

- conflict → `Attention.RED`, reason `PR #7: merge conflict — no issue, so no bot fixes it`;
- failing CI → red, reason names `CI failing`; both → one reason naming both;
- `mergeable_state="behind"` only → `Attention.NONE`, no reasons;
- untrusted author + conflict → `DARK_RED`, both reasons;
- draft with failing CI → red (no draft exception);
- no health → `NONE`.
