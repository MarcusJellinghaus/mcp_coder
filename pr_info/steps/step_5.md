# Step 5 — Hold contributor (`LabelHold`, `BlockerHold`, why-lines)

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_5.md`), then issue #1576 (Contributors → `hold.py`, Hold contributor order; the held-row acceptance criteria).
> Implement test-first: write `tests/hub/core/assess/test_hold.py` and update the contributor pin, see them fail, implement, and run format, pylint, mypy and the fast unit tests.
> Commit once with message `feat(hub): hold contributor with label and blocker reasons`.

## WHERE

- `src/mcp_coder/hub/core/assess/hold.py`: new.
- `src/mcp_coder/hub/core/assess/__init__.py`: register `HoldContributor()` between `AttentionContributor()` and `NextActionContributor()`.
- `tests/hub/core/assess/test_hold.py`: new.
- `tests/hub/core/assess/test_next_action.py`: `test_contributor_spec` pin.
- `tests/hub/conftest.py`: `make_issue` returns `"blocked_by_open": 0` by default. Without it, every fixture issue reads as `None` (unknown), so the hold contributor adds `dependencies unknown` to every row. That breaks the exact-why asserts in `test_next_action.py` (`row.why == ()` for the launch and context rows, and the full list in `test_why_lines`). Tests that need `None` or a count set the key on the returned dict.

## WHAT

```python
@dataclass(frozen=True)
class LabelHold(HoldReason):           # text = label name as written on the issue
    color: str = ""
    description: str = ""

@dataclass(frozen=True)
class BlockerHold(HoldReason):         # text = "blocked by #N (owner/repo)" / "+K more" / "blocked by N"
    ref: IssueRef | None = None        # IssueRef from hub.core.links; state "open"

def blocker_holds(count: int, blockers: Sequence[IssueKey]) -> list[BlockerHold]
def issue_ref_text(key: IssueKey) -> str          # "#N (owner/repo)"

class HoldContributor:
    name = "hold"
    order = 150                                    # must stay < 300 (next_action)
    def contribute(self, facts: RowFacts, ctx: AssessContext, draft: RowDraft) -> None
```

## ALGORITHM

```
issue = facts.issue.value (return if None); key = facts.key; open_count = issue.get("blocked_by_open")
for name in ignore_reasons(issue["labels"], has_open_blocker(issue), ctx.labels.ignore_labels):
    if name == BLOCKED_BY_DEPENDENCY: reasons += blocker_holds(open_count, ctx.links.open_blockers.get(key, ()))
    else: spec = ctx.labels.ignore_specs.get(name.lower())
          if spec and spec.epic and key in ctx.links.is_parent: continue
          reasons.append(LabelHold(name, spec.color if spec else "", spec.description if spec else ""))
draft.hold_reasons.extend(reasons); draft.held = bool(draft.hold_reasons)
why: one line per reason (LabelHold: "held: <name> — <description>"; BlockerHold: "held: <text>");
     "dependencies unknown" if open_count is None; "blocks " + ", ".join(issue_ref_text(k) for k in links.blocking.get(key, ()))
```

`blocker_holds(count, blockers)`:
- No blockers → `[BlockerHold(f"blocked by {count}")]`.
- Otherwise one `BlockerHold(f"blocked by {issue_ref_text(k)}", ref=IssueRef(k, "open"))` per blocker.
- Plus `BlockerHold(f"+{count - len(blockers)} more")` when `len(blockers) < count`.

## HOW

- Import `BLOCKED_BY_DEPENDENCY`, `has_open_blocker` and `ignore_reasons` from `mcp_coder.workflow_utils.issue_helpers`.
- Import `IssueRef` from `..links`.
- Runs on context rows too: the marker and the tooltip show for them. `next_action` (300) already skips context rows and turns `draft.held` into `held: <first reason text>` for rows without a session. A session row keeps its vscodeclaude decision. `next_action.py` is not edited.
- "dependencies unknown" is a why-line only, never a `HoldReason`.
- F3's `pr_cell.is_held` stays as is; the accepted difference is in the issue's Constraints.

## DATA

`draft.hold_reasons: list[HoldReason]` (`LabelHold` / `BlockerHold`), `draft.held: bool`, `draft.why` lines.

## Tests (`tests/hub/core/assess/test_hold.py`, table-driven via `make_row_facts` / `make_context`)

- `wait` label → one `LabelHold` with the fixture colour and description; `held`.
- `Epic` label:
  - on an `is_parent` key → no reason, not held;
  - on a non-parent → held.
- Adding `"epic": true` to `wait` in a test config (via `catalogue_from_config`) exempts it on a parent. This proves the rule is data-driven.
- `blocked_by_open` 2 with `open_blockers` of two keys in different repos → two lines `blocked by #N (owner/x)`.
- Count 3 with one open blocker → that line + `+2 more`.
- Count 2, no refs → `blocked by 2`.
- `blocked_by_open` None → why `dependencies unknown`, not held.
- `links.blocking[key] = (a, b)` → why `blocks #a (…), #b (…)`, not held.
- Through `assess_row` with `CONTRIBUTORS`:
  - a held row without a session gets next action `held: wait`;
  - with a `StatusRow`, the row's own action stays.
- `test_contributor_spec`: `(status 100, pr_cell 110, attention 120, hold 150, next_action 300)`.
- The existing exact-why asserts in `test_next_action.py` pass unchanged with the `make_issue` default `blocked_by_open: 0`.
