# Step 1 — `PrCell` fields: `mergeable_state`, `escalation_target`, `bot_on`

## LLM prompt

> Read `pr_info/steps/summary.md` (design change 1) and this file. Implement
> step 1 only, test first: write the tests below, then the code, then make all
> project checks pass. One commit.

## WHERE

- `src/mcp_coder/hub/core/assess/pr_cell.py`
- `src/mcp_coder/hub/core/pr_rows.py`
- `tests/hub/core/assess/test_pr_cell.py`
- `tests/hub/core/test_pr_rows.py`
- `docs/hub/data-model.md` (PR cell table near the `merge_ready` row)

## WHAT

```python
@dataclass(frozen=True)
class PrCell:
    ...                                   # existing fields unchanged
    mergeable_state: str | None = None    # PrHealth.mergeable_state of an open PR
    escalation_target: str | None = None  # escalation_target(health): internal label id
    bot_on: bool = False                  # Launch bot on for the row's repo
```

## HOW

- `pr_cell.py` imports `escalation_target` from
  `mcp_coder.workflows.pr_health.assess` and `cycle_repos` from
  `..cycles.base` (same import `next_action.py` already uses).
- In `PrCellContributor.contribute` compute once:
  `bot_on = facts.repo.name in cycle_repos("bot", ctx.repos, ctx.settings, ctx.options)`
  and pass `bot_on=bot_on` to every `PrCell(...)` it builds.
- Open-PR cell: `mergeable_state=health.mergeable_state`,
  `escalation_target=escalation_target(health)`.
- No-PR cell (branch CI failing): `escalation_target=escalation_target(health)`
  (the coordinator escalates it to `failing_ci`).
- Label-only cell (no health / kept row): `escalation_target` stays `None`.
- `pr_rows._pr_cell`: set `mergeable_state=health.mergeable_state` when a health
  exists; `escalation_target` and `bot_on` keep their defaults.

## ALGORITHM

```
bot_on = repo in cycle_repos("bot", ...)
if health is None: label-only cell (bot_on), return
if no PR: cell(flags, escalation_target(health), bot_on) if flags
else: cell(..., mergeable_state, escalation_target(health), bot_on)
```

## DATA

`PrCell` as above; `escalation_target` is one of `"merge_conflict"`,
`"failing_ci"`, `"pr_review_comments"` or `None`.

## Tests (write first)

`tests/hub/core/assess/test_pr_cell.py`:
- conflict → `escalation_target == "merge_conflict"`, `mergeable_state == "dirty"`;
- failing CI → `"failing_ci"`; final alerts → `"pr_review_comments"`;
  trusted feedback → `"pr_review_comments"`; clean → `None`;
- conflict + failing CI → `"merge_conflict"` (coordinator order);
- no PR, branch CI failing → cell with `escalation_target == "failing_ci"`;
- `bot_on` is `True` with Launch bot on for the repo (settings as `BOT_ON` in
  `tests/hub/core/assess/next_action_rows.py`), `False` otherwise and with
  `--no-launch`.

`tests/hub/core/test_pr_rows.py`:
- PR-row cell carries `mergeable_state`; `escalation_target is None`,
  `bot_on is False`.

Update existing tests that compare whole `PrCell` values with the new fields.
