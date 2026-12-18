# Step 5 — Colour on PR rows without an issue

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_5.md`.
> Write the tests first, then the code. Keep the change to what this step
> lists. One commit for the step.

## WHERE

- `src/mcp_coder/hub/core/assess/attention.py` (make `_review_problems` public)
- `src/mcp_coder/hub/core/pr_rows.py` (`_attention`)
- Tests: `tests/hub/core/test_pr_rows.py`, `tests/hub/core/assess/test_attention.py`
  (only if it references `_review_problems`)

## WHAT

```python
# attention.py — renamed, body unchanged
def review_problems(health: PrHealth) -> list[str]:
    """Return the problems that need a review process (final alerts, trusted feedback)."""

# pr_rows.py
def _attention(data: PrRowData) -> tuple[Attention, tuple[str, ...]]: ...
```

## HOW

- Rename `_review_problems` → `review_problems` (use the rename tool; update
  `_pr_rules`). Issue-row rules stay as they are.
- `pr_rows._attention`: red reasons = `automated_problems(health) + review_problems(health)`.
  Dark red for untrusted unchanged; `behind base` still gives no tint.
- Update `_attention`'s docstring.

## ALGORITHM

```
reasons = list(untrusted_reasons(health)); level = DARK_RED if reasons else NONE
if problems := automated_problems(health) + review_problems(health):
    reasons.append(f"PR #{n}: {', '.join(problems)} — {PR_ROW_RED_REASON}")
    level = max(level, RED)
```

## DATA

- Reason example: `PR #7: code-scanning alerts, review feedback — no issue, so no bot fixes it`.

## Tests (write first)

- Red for: final alerts; trusted threads; trusted changes requested; trusted
  comments (`trusted_feedback=True`); conflict and CI failing as today.
- No tint for: alerts not final; `behind base` alone; green PR.
- Dark red for untrusted author / untrusted feedback as today; with both an
  untrusted reason and a problem the level is `max(DARK_RED, RED)` and the
  reasons list both.
- Untrusted comment ignored end to end: a `PrRowData` whose health comes from
  `assess_open_pr` (fake `pr_cache` as in `test_assess_open_pr.py`) on a
  green PR with one untrusted conversation comment newer than `handled_at`
  → `Attention.NONE`, no reasons, and the PR cell's flags contain neither
  `untrusted feedback` nor `comments` (same result as without the comment).
