# Step 5 — `attention` contributor

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_5.md`.
> Steps 2–4 must be done (`StatusInfo.attention`, `PR`, `is_held`); if not,
> write one line to `pr_info/.blocked.txt` and stop. TDD: write
> `tests/hub/core/assess/test_attention.py` first (table-driven). Run pylint,
> mypy, ruff, lint-imports, tach, vulture and the fast pytest run; all must
> pass. Format with `run_format_code`. One commit:
> "feat(hub): add attention contributor".

## WHERE

- new `src/mcp_coder/hub/core/assess/attention.py`
- `src/mcp_coder/hub/core/assess/__init__.py` (register)
- new `tests/hub/core/assess/test_attention.py`
- `tests/hub/core/assess/test_next_action.py::test_contributor_spec`

## WHAT

```python
LEVELS: dict[str, Attention] = {"yellow": Attention.YELLOW, "red": Attention.RED,
                                "dark_red": Attention.DARK_RED}
LABEL_REASONS: dict[str, str] = {
    "yellow": "automation handles it",
    "red": "needs you; a process covers it",
    "dark_red": "no process covers it; take a look",
}

class AttentionContributor:
    name = "attention"
    order = 120
    def contribute(self, facts: RowFacts, ctx: AssessContext, draft: RowDraft) -> None: ...
```

## HOW

- Label level from the resolved `draft.status.attention` (catalogue in
  `AssessContext.labels`; never `load_labels_config()`), reason
  `f"{status.name}: {LABEL_REASONS[level]}"`.
- PR rules only when `facts.get(PR)` has a value (no PR-based level until a
  PR fact exists; a partial `PrHealth` works because failed checks are `None`).
- `is_held` imported from `.pr_cell`; `PrHealth` properties
  `merge_conflict`, `ci_failed`, `untrusted_logins`.
- Every emit goes through `draft.raise_attention(level, reason)` (max wins).
- Does not skip context rows.
- Register: `CONTRIBUTORS = [StatusContributor(), PrCellContributor(), AttentionContributor(), NextActionContributor()]`.

## ALGORITHM

```
if draft.status and draft.status.attention: raise(LEVELS[...], label reason)
health = fact.value if (fact := facts.get(PR)) else None; if health is None: return
held = is_held(facts, ctx); is_10 = draft.status and draft.status.internal_id == "pr_created"
problems = [names of: merge conflict, CI failing, code-scanning alerts (final, non-empty), review feedback (trusted)]
prefix = f"PR #{pr_number}: " if pr_number is not None else ""   # no PR: no number, never "PR #None"
if is_10 and not held and (merge_conflict or ci_failed): YELLOW f"{prefix}<problem> — the coordinator escalates on its next cycle"
if is_10 and ((alerts_final and alerts) or trusted_feedback is True): RED "PR #n: <alerts / review feedback> not yet escalated"
if held and problems: RED "held: automation won't handle <problems>"
if is_10 and branch_status in ("not_found", "ambiguous"): DARK_RED "status-10 but branch <status>"
if author_trusted is False: DARK_RED "untrusted PR author @x"; if untrusted_logins: DARK_RED "untrusted PR feedback from @a"
```

## DATA

- Writes only `draft.attention` / `draft.attention_reasons`.

## Tests (`tests/hub/core/assess/test_attention.py`)

Local catalogue with `attention` values (`pr_created` none, `merge_conflict`
yellow, `pr_review_comments` red, `merge_failed` dark_red, `code_review` none)
and ignore label `blocked`; `assess_row` with status, pr_cell and attention
contributors. Table-driven, one row per rule:

- Label data: 71 → YELLOW, 91 → RED, 99f → DARK_RED, 07 → NONE, each with one reason.
- Changing `attention` in the test config (e.g. 07 → `"red"`) changes the
  level without code changes.
- status-10 + conflict → YELLOW; + failing CI → YELLOW; held → RED instead.
- status-10, no PR (`pr_number=None`), failing CI → YELLOW, reason starts
  with "CI failing" and contains no "PR #".
- status-10 + trusted feedback → RED; + final alerts → RED; non-final alerts → NONE.
- Held status-82 row with failing CI → RED (label YELLOW raised to RED).
- status-10 + branch `not_found` / `ambiguous` → DARK_RED.
- Untrusted author → DARK_RED; untrusted feedback → DARK_RED.
- status-10 without PR fact → NONE; partial `PrHealth` (ci None, conflict
  True, `lookup_error=("ci",)`) → YELLOW from the conflict only.
- Context row (`selected_by=("all_open",)`) still gets its level.
- "Highest level wins": an `FnContributor` (order 200) raising YELLOW on a
  dark-red row keeps DARK_RED and both reasons.
- `test_contributor_spec`: status 100, pr_cell 110, attention 120, next_action 300.
