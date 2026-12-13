# Step 5 — `extra_labels_dialog` global action + payload

## LLM prompt
Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_5.md`) only.
Steps 1–4 are done. Write the tests first, then the code. One commit: tests +
implementation, checks passing.

## WHERE
- Create `src/mcp_coder/hub/core/actions/extra_labels.py` (model it on the dialog part of `actions/favourites.py`)
- Modify `src/mcp_coder/hub/core/actions/__init__.py` (`ACTIONS`)
- Create `tests/hub/core/actions/test_extra_labels.py`

## WHAT
```python
@dataclass(frozen=True)
class ExtraLabelsPayload:
    """What the Also show labels… dialog offers: the checklist and the saved choice."""
    labels: tuple[str, ...]   # checklist, sorted casefolded
    chosen: tuple[str, ...]   # saved view.extra_labels (cleaned)

def label_choices(issues: Iterable[IssueData], saved: Sequence[str]) -> tuple[str, ...]:
    """Return the non-status labels of ``issues`` plus ``saved``, deduped and sorted casefolded."""

def _extra_labels_dialog(ctx: ActionContext, row: RowView | None) -> ActionResult:
    """Return the dialog's input; changes nothing."""

EXTRA_LABELS_DIALOG = Action(
    id="extra_labels_dialog", label="Also show labels…", order=65,
    scope="global", applies=_always, run=_extra_labels_dialog,
)
```

## HOW
- `_always` from `.menu` (as `actions/favourites.py` does).
- Issues: `ctx.snapshot.issues.values()` — the snapshot holds the shown repos' cached issues only.
- Saved: `clean_extra_labels(ctx.settings.get(EXTRA_LABELS_KEY, []))`.
- Register `EXTRA_LABELS_DIALOG` in `ACTIONS` right after `ADD_FAVOURITE_DIALOG` (`HISTORY` must stay last).

## ALGORITHM
```
label_choices(issues, saved):
    seen = {}                                 # casefold -> spelling, saved spellings first
    for name in saved, then each non-status label of each issue: seen.setdefault(name.casefold(), name)
    return tuple(seen[k] for k in sorted(seen))
_extra_labels_dialog(ctx, row):
    saved = clean_extra_labels(...); return ActionResult(ok=True, payload=ExtraLabelsPayload(label_choices(ctx.snapshot.issues.values(), saved), tuple(saved)))
```
Non-status = `status_labels` from `mcp_coder.jenkins_operations.console_log` excluded.

## DATA
`ExtraLabelsPayload(labels=("bug", "docs", "hub"), chosen=("bug",))`.

## Tests
- `label_choices`: status labels left out; casefolded dedupe; sorted casefolded; a saved label absent from every issue is listed; saved spelling wins.
- Action: registered in `ACTIONS`, global, label "Also show labels…", applies with no row; `run` returns ok with the expected payload (snapshot built with `make_snapshot(issues=...)`, settings with `view.extra_labels`).
