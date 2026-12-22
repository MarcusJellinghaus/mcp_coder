# Step 7 — Coordinator on the model

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_7.md`.
> Write the tests first, then the code. One commit: tests, implementation, checks green.

## Goal

The coordinator's bot-pickup set, its eligibility filter (written twice in `core.py` and
once more in `park.py`), the blocked-promotion targets, name → id and the category
grouping all come from the model. `cycle.py` only loses lines.

## WHERE

- `config/label_config.py` — `LabelCatalogue.only_label_in`.
- `workflows/coordinator/core.py` — `_filter_eligible_issues`, `get_eligible_issues`.
- `workflows/coordinator/park.py` — `issues_to_park`, `park_issues`.
- `workflows/coordinator/cycle.py:18,285,349,367` — pass the catalogue.
- `workflows/coordinator/issue_stats.py` — `group_issues_by_category`, `display_statistics`, the runner (~289).

## WHAT

```python
class LabelCatalogue:
    def only_label_in(self, category: Category, labels: Iterable[str]) -> str | None:
        """Return the issue's single label of ``category``; None for none or several."""

# core.py
def _is_eligible(issue: IssueData, labels: LabelCatalogue) -> bool:
    """Exactly one bot_pickup label and not ignored (ignore label or open blocker)."""

# park.py
def issues_to_park(issues: list[IssueData], labels: LabelCatalogue) -> list[ParkCandidate]: ...
def park_issues(repo_name, repo_identifier, issue_manager, candidates, labels: LabelCatalogue) -> list[int]: ...

# issue_stats.py
def group_issues_by_category(issues: list[IssueData], labels: LabelCatalogue) -> dict[str, dict[str, list[IssueData]]]: ...
def display_statistics(grouped_issues, labels: LabelCatalogue, ...) -> None: ...
```

## HOW

- `core.py`: both functions call `load_label_catalogue()` once and filter with `_is_eligible`;
  `_filter_eligible_issues` keeps its `state == "open"` check before it. `get_eligible_issues`
  passes the catalogue to `issues_to_park`.
- `park.py`: `targets = {to: blocked for _, to, blocked in labels.promotions() if blocked}`;
  `pickup = labels.only_label_in("bot_pickup", issue["labels"])`;
  `ignore_reason(issue, labels)`; ids via `labels.statuses[candidate.from_label].internal_id`.
  Module still must not import `core` or `cycle`.
- `cycle.py`: `labels = load_label_catalogue()` replaces the raw load (same line count or fewer);
  pass `labels` to `issues_to_park` / `park_issues`. Do not add lines.
- `issue_stats.py`: categories from `info.category`, display order from `labels.statuses.values()`;
  valid status labels = `labels.statuses`.
- Keep `get_promotions` in `label_config.py`: define-labels still uses it until step 10.
- Remove now-unused raw imports in these modules.

## ALGORITHM

```
only_label_in(category, labels):
    found = {l for l in labels if (info := self.status(l)) is not None and info.category == category}
    return next(iter(found)) if len(found) == 1 else None
_is_eligible(issue, labels):
    return labels.only_label_in("bot_pickup", issue["labels"]) is not None and ignore_reason(issue, labels) is None
```

## DATA

`str | None`; the grouped dict keeps today's shape (`human_action` / `bot_pickup` / `bot_busy` / `errors`).

## TESTS

- `tests/config/test_label_catalogue.py`: `only_label_in` — none, one, two of the category, a label of
  another category, an unknown `status-*` label.
- `tests/workflows/coordinator/test_core_eligibility.py`: patches of `load_labels_config` /
  `get_labels_config_path` become `core.load_label_catalogue` patched with
  `lambda: catalogue_from_config(data)` (data from `minimal_labels_config()` plus entries as needed),
  or the shipped labels.
- `tests/workflows/coordinator/test_park.py`, `test_issue_stats.py`,
  `tests/cli/commands/coordinator/test_issue_stats_cli.py`; coordinator cycle tests that pass
  `labels_config` dicts to `issues_to_park` / `park_issues`.
- `tests/hub/test_awaiting_blocker_loop.py:118,128`: it passes a raw `labels_config` dict
  (`load_labels_config(get_labels_config_path())`) to `issues_to_park`; pass `load_label_catalogue()` instead
  and drop the raw imports.
- `tests/hub/core/cycles/` tests that call into `coordinator.cycle` if they patch the raw loader.
- Slow / integration tests: none.
