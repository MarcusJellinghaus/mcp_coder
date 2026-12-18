# Step 7 — Right-click "Mark comments handled"

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_7.md`.
> Write the tests first, then the code. Keep the change to what this step
> lists. One commit for the step.

## WHERE

- New `src/mcp_coder/hub/core/actions/comments_handled.py`
- `src/mcp_coder/hub/core/actions/__init__.py` — register in `ACTIONS`
- New `src/mcp_coder/hub/ui/comments_handled.py` — Qt-free UI handler
- `src/mcp_coder/hub/ui/extensions/__init__.py` — register in `UI_ACTIONS`
- Tests (new): `tests/hub/core/actions/test_comments_handled.py`,
  `tests/hub/ui/test_comments_handled.py`

## WHAT

```python
# core/actions/comments_handled.py
def _applies(row: RowView | None, repo: RepoName | None, snapshot: HubSnapshot) -> bool:
    """Return whether the row is a PR row (a PR without an issue row)."""

MARK_COMMENTS_HANDLED = Action(
    id="mark_comments_handled",
    label="Mark comments handled",
    order=135,
    scope="row",
    applies=_applies,
    run=_no_op,          # from .menu, like Star
)

# ui/comments_handled.py
def mark_comments_handled_handler(
    result: ActionResult,
    key: IssueKey | None,
    repo: RepoName | None,
    engine: HubEngineLike,
    run_action: RunAction,
) -> None:
    """Store now as the PR's handled watermark and re-run pr_health; a failed run or no key changes nothing."""
```

## HOW

- Same pattern as Star / Unstar (`actions/favourites.py`,
  `ui/favourite_dialog.set_favourite_handler`): `run` cannot write settings
  (`ActionContext.settings` is a frozen snapshot), so the UI handler writes.
- Handler writes through `engine.settings` (already on `HubEngineLike` via
  `ToggleTarget`) — no new engine method, no protocol change:
  `engine.settings.update(COMMENTS_HANDLED_KEY, lambda old: mark_comments_handled(old, key, now), notify=False)`,
  then `engine.refresh(PR_HEALTH)` (`sources.pr_health.SOURCE_NAME`). Write
  first, refresh second, so the run sees the new watermark.
- `notify=False`: the change callback would refresh `issue_cache` and stop
  cycles, which a watermark does not need.
- Module docstrings: nothing is written to GitHub; takes effect on the next
  `pr_health` run.

## ALGORITHM

```
del repo, run_action
if not result.ok or key is None: return
now = utc_now()
engine.settings.update(COMMENTS_HANDLED_KEY, lambda old: mark_comments_handled(old, key, now), notify=False)
engine.refresh(PR_HEALTH)
```

## DATA

- `ActionResult(ok=True)` from `_no_op`; the handler returns nothing.

## Tests (write first)

- action: applies on a `kind="pr"` row, not on an issue row or `None`;
  `MARK_COMMENTS_HANDLED in ACTIONS`; `run` returns ok.
- handler (with `tests/hub/fakes.FakeEngine(settings_path=tmp_path / "hub.json")`):
  ok result → `engine.settings.get("prs.comments_handled")` holds the PR key
  with a seconds-precision UTC value and `engine.refreshes == [("pr_health", False)]`;
  not-ok result or `key=None` → no write, no refresh.
- `UI_ACTIONS["mark_comments_handled"] is mark_comments_handled_handler`.
