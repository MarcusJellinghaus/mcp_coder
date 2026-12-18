# Step 4 — `review requested` flag

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_4.md`.
> Write the tests first, then the code. Keep the change to what this step
> lists. One commit for the step.

## WHERE

- `src/mcp_coder/workflows/pr_health/assess.py` (`PrHealth.requested_reviewers`, `_with_pr`)
- `src/mcp_coder/hub/core/assess/pr_cell.py` (`health_flags`)
- Tests: `tests/hub/core/assess/test_pr_cell_order.py`,
  `tests/workflows/pr_health/test_assess_open_pr.py` (and the `assess_pr`
  found-PR test that checks `_with_pr` fields, if any)

## WHAT

```python
# PrHealth
requested_reviewers: tuple[str, ...] | None = None
"""User logins with a pending review request (open-PR list); GitHub drops a
reviewer once they review. Team requests are not included. None = no PR."""
```

## HOW

- `_with_pr`: `requested_reviewers=tuple(pr.get("requested_reviewers") or ())`.
  `_with_pr` serves both `assess_pr` (issue rows) and `assess_open_pr`.
- `health_flags`: insert after `unstable`, before `draft`:
  `PrFlag("review requested", f"waiting for {', '.join('@' + l for l in logins)}")`
  when `health.requested_reviewers` is non-empty.
- `review requested` is a bad flag for `shown_flags` (it is not in
  `GOOD_NEWS`), so it hides `CI passed` / `approved` — no extra code.

## ALGORITHM

```
if logins := health.requested_reviewers:
    flags.append(PrFlag("review requested",
                        "waiting for " + ", ".join(f"@{l}" for l in logins)))
```

## DATA

- Filter value / cell text: `review requested`; tooltip:
  `review requested: waiting for @alice, @bob`.

## Tests (write first)

- `assess_open_pr` with `requested_reviewers=["alice"]` on the PR →
  `health.requested_reviewers == ("alice",)`; missing key → `()`.
- Flag present and placed between `unstable` and `draft` in the full order.
- Green + review requested: cell text shows `review requested`, not `CI passed`.
