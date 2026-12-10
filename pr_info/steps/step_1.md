# Step 1 — `unowned` contributor: yellow row for an unassigned human step

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md` only.
> Write the tests first (TDD), then the contributor. Run mypy, ruff and the
> pytest unit filter on the changed test files, then the full unit suite once;
> fix any full-pipeline expectations the new yellow level changes. Format the
> code and produce exactly one commit for this step.

## WHERE

- new `src/mcp_coder/hub/core/assess/unowned.py`
- `src/mcp_coder/hub/core/assess/__init__.py`
- new `tests/hub/core/assess/test_unowned.py`
- `tests/hub/core/assess/test_next_action.py`
- `docs/hub/data-model.md` (the `attention` row of the RowView table, ~line 358)

## WHAT

```python
# src/mcp_coder/hub/core/assess/unowned.py
UNOWNED_REASON = "nobody assigned — no session will start"

class UnownedContributor:
    name = "unowned"
    order = 170
    def contribute(self, facts: RowFacts, ctx: AssessContext, draft: RowDraft) -> None: ...
```

Module docstring: what the rule is and why the order — must run after `status`
(100), `attention` (120, so the reason follows the label reason) and `hold`
(150, reads `draft.held`); before `next_action` (330). Skips context rows.

## HOW

- Imports: `Attention`, `AssessContext`, `RowFacts` from `..model`; `RowDraft`
  from `.base`; `AWAITING_BLOCKER_ID` from `.awaiting_blocker`.
- `assess/__init__.py`: import `UnownedContributor`; insert `UnownedContributor()`
  into `CONTRIBUTORS` directly after `RelationsContributor()`.
- No helper function; the predicate lives inline in `contribute`.

## ALGORITHM

```
issue = facts.issue.value; status = draft.status
if issue is None or issue["state"] != "open" or draft.context: return
if status is None or not status.session_eligible or status.default: return
if status.internal_id == AWAITING_BLOCKER_ID or draft.held: return
if facts.key in ctx.links.is_parent or draft.assignment != "none": return
draft.raise_attention(Attention.YELLOW, UNOWNED_REASON)
```

## DATA

- No return value; writes `draft.attention` (max with YELLOW) and appends
  `UNOWNED_REASON` to `draft.attention_reasons`.

## Tests (write first)

### `tests/hub/core/assess/test_unowned.py`

- Test-local catalogue: `copy.deepcopy(CATALOGUE_CONFIG)` (from
  `tests.hub.catalogue_config`) and
  - give the `status-01b` entry `"vscodeclaude": {"commands": ["/x"]}` (it is
    session-eligible in the real `labels.json`; in the fixture it is not, so the
    01b case would pass trivially without this);
  - add `status-07:code-review` (`internal_id` `code_review`, `human_action`,
    commands), `status-91:pr-review-comments` (`pr_review_comments`,
    `human_action`, `"attention": "red"`, commands) and `status-10:pr-created`
    (`pr_created`, `human_action`, no commands).
- Run the row through the real pipeline order with
  `assess_row(facts, ctx, CONTRIBUTORS, selected_by=..., stale=frozenset())`
  (as `test_next_action._row` does), so `status`, `attention` and `hold` set the
  draft. `make_issue`, `make_row_facts`, `make_context(labels=..., links=...)`
  from `tests.hub.conftest`; `me` defaults to `"me"`.
- `test_contributor_spec`: `(name, order) == ("unowned", 170)`.
- One parametrised test (ids per case): inputs labels, assignees, state, extra
  labels (`wait` → held), `is_parent`, `selected_by`; expected
  `UNOWNED_REASON in row.attention_reasons` and `row.attention`.
  | case | expected |
  |---|---|
  | S04, no assignee | YELLOW, reason |
  | S07, no assignee | YELLOW, reason |
  | S91, no assignee | RED (label wins), reason listed after the label reason |
  | S04, assignee `me` / `other` | no reason, NONE |
  | S01 (default) | no reason |
  | S01b | no reason |
  | S04 + `wait` label (held) | no reason |
  | S04, key in `LinkIndex(is_parent=...)` | no reason |
  | S10 (not session-eligible) | no reason |
  | S04, `state="closed"` | no reason |
  | S04, `selected_by=("all_open",)` (context row) | no reason |
  | S02 (bot status, not session-eligible) | no reason |

  For the S91 case also assert the reason order:
  `row.attention_reasons.index(UNOWNED_REASON) > 0`.

### `tests/hub/core/assess/test_next_action.py`

- `test_contributor_spec`: insert `("unowned", 170)` after `("relations", 160)`,
  add `isinstance(CONTRIBUTORS[6], UnownedContributor)`, shift the later indices
  by one. The `max(order) == NextActionContributor.order` assertion stays.
- Extend the existing `test_assign_to_a_human` (do not add a near-duplicate
  test): for its `_row(_facts(assignees=()))` row (S04) also assert
  `attention is Attention.YELLOW` and `UNOWNED_REASON in attention_reasons`;
  its second row (no status label) keeps only the `next_action` assertion.

### Other tests

Run the full unit suite once. Full-pipeline tests with unassigned
session-eligible rows (fixtures default to no assignees) may now see YELLOW and
the extra reason; update those expectations — that is the intended behaviour.
Do not change production code to avoid them.

## Docs

`docs/hub/data-model.md`, RowView table, `attention` row: add the source
"nobody assigned at a session-eligible human step (`unowned`, order 170)" to the
"max over contributors" list.

## Checks

mypy, ruff, pytest (targeted, then full unit suite once), format, one commit:
`feat(hub): highlight unassigned human-step issues in yellow`.
